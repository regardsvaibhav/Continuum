import { useEffect, useState } from 'react'
import { Amplify } from 'aws-amplify'
import {
  signIn,
  confirmSignIn,
  signUp,
  confirmSignUp,
  resendSignUpCode,
  fetchAuthSession,
} from 'aws-amplify/auth'
import { cognitoUserPoolsTokenProvider } from 'aws-amplify/auth/cognito'
import { sharedInMemoryStorage } from 'aws-amplify/utils'
import { QRCodeSVG } from 'qrcode.react'
import { accountConfig, signIn as hosted, startDirectSession } from './client'
import './account.css'

const prompts = {
  login: ['Sign in', 'Use your Continuum username and password.', 'Sign in'],
  register: [
    'Create account',
    'Verify your email, then ask your administrator for a workspace role.',
    'Create account',
  ],
  verify: ['Verify your email', 'Enter the six-digit code sent to your email.', 'Verify email'],
  password: ['Choose a new password', 'Replace your temporary password to continue.', 'Set password'],
  setup: [
    'Set up your authenticator',
    'Scan the QR code with an authenticator app, then enter its six-digit code.',
    'Verify and sign in',
  ],
  mfa: [
    'Two-step verification',
    'Enter the current six-digit code from your authenticator app.',
    'Verify and sign in',
  ],
}
const errors = {
  UsernameExistsException: 'That username is unavailable. Choose another or sign in.',
  CodeMismatchException: 'That code did not match. Check the current code and try again.',
  ExpiredCodeException: 'This code expired. Request a new one.',
  NotAuthorizedException: 'Check your username and password, or restart an expired sign-in.',
  UserNotFoundException: 'Check your username and password.',
  TooManyRequestsException: 'Too many attempts. Wait a moment and try again.',
  LimitExceededException: 'The request limit was reached. Please try again later.',
  InvalidPasswordException: 'Check the password requirements below and try again.',
  CodeDeliveryFailureException: 'Email delivery failed. Check the address and try again.',
  NetworkError: 'Unable to reach Cognito. Check your connection and try again.',
}

export default function Account() {
  const [step, setStep] = useState(() =>
      new URLSearchParams(location.search).has('signup') ? 'register' : 'login',
    ),
    [name, setName] = useState(''),
    [email, setEmail] = useState('')
  const [password, setPassword] = useState(''),
    [match, setMatch] = useState(''),
    [code, setCode] = useState('')
  const [setup, setSetup] = useState(null),
    [busy, setBusy] = useState(false)
  const [error, setError] = useState(''),
    [message, setMessage] = useState('')
  const available = !!accountConfig().userPoolId
  useEffect(() => {
    if (!available) return
    Amplify.configure({ Auth: { Cognito: accountConfig() } })
    // Only the short-lived access token is persisted by the app, scoped to this browser tab.
    cognitoUserPoolsTokenProvider.setKeyValueStorage(sharedInMemoryStorage)
  }, [available])
  const [title, sub, action] = prompts[step]
  const create = step === 'register' || step === 'password'
  const needsCode = ['verify', 'setup', 'mfa'].includes(step)
  const rules = [
    [password.length >= 8, 'At least 8 characters'],
    [/[a-z]/.test(password) && /[A-Z]/.test(password), 'Uppercase and lowercase letters'],
    [/[0-9]/.test(password), 'A number'],
    [/[^A-Za-z0-9]/.test(password), 'A special character or a space'],
    [password.length > 0 && password.trim() === password, 'No leading or trailing spaces'],
    [password.length > 0 && password === match, 'Passwords match'],
  ]
  function move(next, notice = '') {
    if (next === 'login' || next === 'register')
      window.history.replaceState(null, '', next === 'register' ? '/?signup' : '/')
    setPassword('')
    setMatch('')
    setCode('')
    setMessage(notice)
    setError('')
    setStep(next)
    if (next !== 'setup') setSetup(null)
  }
  async function advance(result) {
    if (result.isSignedIn) {
      const session = await fetchAuthSession()
      startDirectSession(session.tokens?.accessToken)
      return
    }
    const next = result.nextStep
    switch (next.signInStep) {
      case 'CONFIRM_SIGN_IN_WITH_NEW_PASSWORD_REQUIRED':
        return move('password')
      case 'CONTINUE_SIGN_IN_WITH_TOTP_SETUP':
        setSetup(next.totpSetupDetails)
        return move('setup')
      case 'CONFIRM_SIGN_IN_WITH_TOTP_CODE':
        return move('mfa')
      case 'CONFIRM_SIGN_UP':
        return move('verify', 'Use your verification code or request a new code.')
      default:
        return move('login', 'This account needs another verification method. Contact your workspace administrator.')
    }
  }
  async function submit(e) {
    e.preventDefault()
    if (busy) return
    if (create && !rules.every(([ok]) => ok)) {
      setError('Complete the password checklist to continue.')
      return
    }
    const username = name.trim()
    setBusy(true)
    setError('')
    setMessage('')
    try {
      if (step === 'register') {
        const result = await signUp({
          username,
          password,
          options: { userAttributes: { email: email.trim() } },
        })
        if (result.isSignUpComplete) move('login', 'Account created. Sign in to continue.')
        else move('verify', 'Check your inbox and spam folder for the verification email.')
      } else if (step === 'verify') {
        await confirmSignUp({ username, confirmationCode: code })
        move('login', 'Email verified. Sign in with your username and password.')
      } else if (step === 'login') {
        await advance(await signIn({ username, password, options: { authFlowType: 'USER_SRP_AUTH' } }))
      } else {
        await advance(await confirmSignIn({ challengeResponse: step === 'password' ? password : code }))
      }
    } catch (e) {
      if (e.name === 'UserNotConfirmedException') move('verify')
      else
        setError(errors[e.name] || 'Unable to complete this step. Try again or contact your administrator.')
    } finally {
      setBusy(false)
    }
  }
  async function resend() {
    if (!name.trim()) return
    setBusy(true)
    setError('')
    setMessage('')
    try {
      await resendSignUpCode({ username: name.trim() })
      setMessage('Check your email for the new code.')
    } catch (e) {
      setError(errors[e.name] || 'Could not send the code. Check the username and try again.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <main className="entry accountPage">
      <div className="accountLayout">
        <section className="intro">
          <div className="wordmark">
            <i /> CONTINUUM <em>INDIA</em>
          </div>
          <h1>National supply operations</h1>
          <p>Plan medical supplies, trace shipments and compare demand forecasts across India.</p>
          <div className="coverage">
            <span>36 states and UTs</span>
            <span>790 districts</span>
            <span>2,370 sites</span>
          </div>
        </section>
        <section className="accountPanel">
          <h2>{title}</h2>
          <p>{sub}</p>
          {error && <div role="alert">{error}</div>}
          {message && <div role="status">{message}</div>}
          {available && (
            <form onSubmit={submit} key={step}>
              {['login', 'register', 'verify'].includes(step) && (
                <label>
                  Username
                  <input
                    required
                    name="username"
                    autoComplete="username"
                    autoCapitalize="none"
                    spellCheck={false}
                    pattern={step === 'register' ? '[a-z][a-z0-9._\\-]{2,62}' : undefined}
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                  />
                  {step === 'register' && (
                    <small>
                      Start with a lowercase letter. Use 3–63 lowercase letters, numbers, periods, underscores
                      or hyphens.
                    </small>
                  )}
                </label>
              )}
              {step === 'register' && (
                <label>
                  Email address
                  <input
                    required
                    type="email"
                    name="email"
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </label>
              )}
              {(create || step === 'login') && (
                <label>
                  {create ? 'New password' : 'Password'}
                  <input
                    required
                    name="password"
                    type="password"
                    minLength={create ? 8 : undefined}
                    maxLength={256}
                    autoComplete={create ? 'new-password' : 'current-password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                </label>
              )}
              {create && (
                <>
                  <label>
                    Confirm password
                    <input
                      required
                      type="password"
                      name="confirmPassword"
                      autoComplete="new-password"
                      value={match}
                      onChange={(e) => setMatch(e.target.value)}
                    />
                  </label>
                  <ul className="requirements">
                    {rules.map(([ok, label]) => (
                      <li key={label} className={ok ? 'pass' : ''}>
                        <span aria-hidden="true">{ok ? '✓' : '·'}</span>
                        {label}
                      </li>
                    ))}
                  </ul>
                </>
              )}
              {step === 'setup' && setup && (
                <div className="setupQr">
                  <QRCodeSVG
                    value={setup.getSetupUri('Continuum India', name.trim()).toString()}
                    size={170}
                    marginSize={2}
                    title="Authenticator setup"
                  />
                  <details>
                    <summary>Enter setup key manually</summary>
                    <code>{setup.sharedSecret}</code>
                  </details>
                </div>
              )}
              {needsCode && (
                <label>
                  {step === 'verify' ? 'Email verification code' : 'Authenticator code'}
                  <input
                    required
                    type="text"
                    name="code"
                    autoComplete="one-time-code"
                    inputMode="numeric"
                    maxLength={6}
                    pattern="[0-9]{6}"
                    value={code}
                    onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
                  />
                </label>
              )}
              <button type="submit" disabled={busy}>
                {busy ? 'Please wait…' : action}
              </button>
              {step === 'verify' && (
                <button type="button" className="link" disabled={busy || !name.trim()} onClick={resend}>
                  Resend code
                </button>
              )}
            </form>
          )}
          <div className="accountFoot">
            {available &&
              (step === 'login' ? (
                <span>
                  New to Continuum?{' '}
                  <button className="link" disabled={busy} onClick={() => move('register')}>
                    Create account
                  </button>
                </span>
              ) : (
                <button className="link" disabled={busy} onClick={() => move('login')}>
                  Back to sign in
                </button>
              ))}
            {step === 'register' && (
              <button className="link" disabled={busy} onClick={() => move('verify')}>
                Already have a verification code?
              </button>
            )}
            {!available && step === 'login' && (
              <button className="link hosted" disabled={busy} onClick={hosted}>
                Sign in with Cognito
              </button>
            )}
          </div>
        </section>
      </div>
    </main>
  )
}
