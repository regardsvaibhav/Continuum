"""Provision an individual pilot user. Suppress emails and never print the temporary password."""

import argparse
import getpass
import re
import secrets
import sys
from pathlib import Path

import boto3

from deploy_india import REGION, STACK, outputs

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from continuum import ontology, compact


def escrow(username):
    name = "/continuum-india/first-login/" + username
    password = secrets.token_urlsafe(28) + "aB9!"
    boto3.client("ssm", region_name=REGION).put_parameter(
        Name=name,
        Value=password,
        Type="SecureString",
        Tier="Standard",
        Overwrite=False,
        Description="Temporary Cognito sign-in for the synthetic India pilot. Remove after password rotation.",
    )
    print("Temporary password saved as SSM SecureString", name)
    return password


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("username")
    parser.add_argument("role", choices=ontology.ACTIONS)
    parser.add_argument("--state")
    parser.add_argument("--district")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--secure-parameter", action="store_true")
    choice.add_argument(
        "--assign-verified", metavar="EMAIL", help="Grant a first role to a confirmed self-registration"
    )
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z][a-z0-9._-]{2,62}", args.username):
        parser.error("Use a lowercase login name of 3 to 63 characters")
    if args.state and args.state not in {s["stateCode"] for s in compact.overview()["states"]}:
        parser.error("Unknown state code")
    if args.district and (
        not args.state or args.district not in {d["districtCode"] for d in compact.districts(args.state)}
    ):
        parser.error("District must belong to the selected state")
    conf = outputs(STACK)
    pool = boto3.client("cognito-idp", region_name=REGION)
    ledger = boto3.resource("dynamodb", region_name=REGION).Table(conf["TableName"])
    user_key = {"UserPoolId": conf["UserPoolId"], "Username": args.username}
    if args.assign_verified:
        user = pool.admin_get_user(**user_key)
        attrs = {a["Name"]: a["Value"] for a in user["UserAttributes"]}
        if not (
            user["Enabled"]
            and user["UserStatus"] == "CONFIRMED"
            and attrs.get("email_verified") == "true"
            and attrs.get("email") == args.assign_verified
        ):
            parser.error("Require an enabled, confirmed account and its exact verified email")
        sub = attrs["sub"]
    else:
        temp = (
            escrow(args.username)
            if args.secure_parameter
            else getpass.getpass("Temporary password (8+ characters, mixed case, digit and symbol) ")
        )
        user = pool.admin_create_user(**user_key, MessageAction="SUPPRESS", TemporaryPassword=temp)["User"]
        sub = next(x["Value"] for x in user["Attributes"] if x["Name"] == "sub")
    record = {"pk": "PRINCIPAL", "sk": sub, "role": args.role, "active": True}
    if args.state:
        record["stateCode"] = args.state
    if args.district:
        record["districtCode"] = args.district
    ledger.put_item(Item=record, ConditionExpression="attribute_not_exists(pk)")
    print("Assigned", args.username, args.role, "at", conf["SiteUrl"])


if __name__ == "__main__":
    main()
