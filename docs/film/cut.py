"""Edit the lines here, then run python docs/film/cut.py to rebuild the kit."""
import base64
import json
import re
import textwrap
import zipfile
from pathlib import Path
from urllib.parse import quote

HERE=Path(__file__).resolve().parent
# start time, chapter, display copy, picture, sound, then timed narration
scenes=[
(0, 'The number', '32',
'Black. A blank four-by-eight grid. At 00:01, thirty-two hairline capsule outlines snap into place, one row per beat. At 00:04, cut to a giant ivory 32. Hold. At 00:08, match one outline to the ring around a facility on the map.',
'One low impact, then the three-note motif. A dry tick under each word of the last line.',
[(1,3,'Thirty-two capsules.'),
 (3.5,7,'Remember that number.'),
 (7,10,'Now look at the size of this.')]),
(10, 'The machine', 'INDIA  /  DIGITAL TWIN',
'Open on the actual India map, already moving. Let the audience find the coast. At 00:14 add 36 STATES & UTs. At 00:17 show 790 DISTRICTS. At 00:20 resolve to 2,370 FACILITIES. The three counts occupy the same coordinates. Keep the pins and the flowing routes visible.',
'The first bass pulse lands with India. Let the rhythm breathe through the counts.',
[(10,15,'We built a digital twin of India’s medical supply chain.'),
 (15,19,'Seven hundred and ninety districts.'),
 (19,24,'Two thousand three hundred and seventy facilities. One connected network.')]),
(24, 'Landfall', 'PURI  /  ODISHA      08:00 IST  ·  18 DEC 2026',
'Select the coastal cyclone. Cut on the amber footprint from India to Districts to Facilities. Open the affected site. Match-cut the point to the zero on Available now. Keep the drug name in frame. Withhold the delay control and the answer on the right.',
'The percussion doubles. Narrow the stereo field as the shot closes on Puri.',
[(24,27.5,'Now put a cyclone off the coast of Odisha.'),
 (28,32,'In Puri, a hospital is out of amoxicillin.'),
 (32,36,'Where can we get more, and how fast?')]),
(36, 'The ontology', 'POSITION  →  BATCH  →  PRODUCT',
'In Explorer, cut one lane and hold on Destination disconnected. Reopen it. Match the line to the real graph. Click Position tracks Batch, then Batch identifies Product. Let the properties change before each cut. Briefly frame the linked-object editor and its cardinality control.',
'One metallic click per link. Drop the bass for half a beat when the route breaks.',
[(36,40,'Cut one road. Watch which facility loses its route.'),
 (40,43.5,'That’s the power of the ontology.'),
 (43.5,47,'Pick a stock position. Follow it to the batch,'),
 (47,50,'the product, the hospital.')]),
(50, 'The evidence', '90 DAYS  /  1,279,800 DAILY RECORDS',
'Cut between the lineage calculation, its source event and Observed issues. Push in on True zero and Missing with matching baselines. Keep Stockout-censored visible. Use a single amber hairline to connect the source row to the calculation.',
'Isolate two distinct ticks on zero and missing. Start the rising texture at 00:56.',
[(50,54,'We can trace the numbers back to the source.'),
 (54,57,'Because a hospital reporting zero'),
 (57,60,'is different from a hospital going silent.')]),
(60, 'The operator', 'OPERATIONS AGENT  /  GLM 5  ·  AMAZON BEDROCK',
'Fill the Agent panel with the delay question. Show the actual response after a hard editorial cut. Expand the plan and the object path. Let the four tool names appear one per beat as editorial type alongside the interface. Follow the source back to Puri. Never animate a fictitious answer.',
'Four short strikes in sequence. Keep the spoken question completely clear.',
[(60,62.5,'Now ask Continuum.'),
 (62.5,66,'“What if the shipment slips seven days?'),
 (66,69,'Find a route. Give me a plan.”'),
 (69,74,'Our agent follows the links it’s allowed to see and shows its work.')]),
(74, 'The clock starts', '8 DAYS TO RECEIPT  /  4,336 CAPSULES SHORT',
'Show the extra delay at seven, one scheduled day plus seven. Move from 0 available to the orange committed line. Read the small unmet-demand figure, then hold it full-frame. Keep the 5,136 reserve gap separate. Avoid showing the end of the comparison yet.',
'Impact on eight days. Leave a breath after the number.',
[(74,78,'One scheduled day plus seven. Eight days to resupply.'),
 (78,84,'At current demand, that leaves us four thousand three hundred and thirty-six capsules short.'),
 (84.5,88,'Then the agent finds stock across town.')]),
(88, 'One ledger', '5,100 TRANSFER  /  36 TO PROCURE',
'Enter District allocation through search. Show three facilities sharing donor capacity. Cut to the district store row. Bracket 7,225 available and 2,125 protected, then reveal 5,100 proposed. Set 36 to procure on its own line. Give the travel-time cell no emphasis yet.',
'Percussion locks to selection, comparison and proposal. Cut the ostinato at 01:40.',
[(88,92,'Three facilities compete for the same supply.'),
 (92,96,'Continuum protects the donor’s reserve and expected use.'),
 (96,100,'Move fifty-one hundred. Request another thirty-six.')]),
(100, 'A second question', 'DEMAND SCENARIO  /  19–22 DEC',
'Wipe the supply numbers clean. A separate forecast branch opens in the agent. Frame the seven-day horizon. Underline 40 percent and the four dates in the steering note. Cut to the original note beside the GLM 5 interpretation in Forecast lab.',
'Space opens around the high three-note motif. No typing sound under narration.',
[(100,103,'Now change the question.'),
 (103,108,'What if an outreach drive lifts demand forty percent for four days?'),
 (108,112,'Tell the agent in plain English.'),
 (112,116,'GLM Five translates that into dates and a demand shift.')]),
(116, 'The fork', '7-DAY SUM OF DAILY MEDIANS  /  3,650  →  4,419',
'Reveal the saved Amazon Chronos-3 chart. Let blue lead orange by six frames using a mask over the existing chart. Keep P10 and P90. Show the seven-day sums, the holdout row, the agent inspecting the forecast and the review control. Leave Use steered untouched.',
'Bring the low pulse back under the two curves. A single click as the review control enters.',
[(116,120,'Amazon Chronos Three gives us two demand curves.'),
 (120,124,'For the week, that’s seven hundred and sixty-nine more capsules.'),
 (124,128,'The agent reads the forecast. You choose the curve.')]),
(128, 'The exception', 'INSULIN  /  HYDERABAD  →  ODISHA',
'Cut to the separate insulin shipment. Trace the plant, depot and split. Snap to the missing sensor evidence, then Usable and Quality hold. Outline the 1,500. Frame Recall batch beside the custody chain. Do not show a recall as completed.',
'A low metal impact introduces insulin. Mute the high pulse for the missing reading.',
[(128,132,'Across the network, an insulin shipment splits.'),
 (132,135,'One sensor stops reporting.'),
 (135,139,'Trace every handoff. Keep fifteen hundred units on hold.'),
 (139,142,'If necessary, recall the batch.')]),
(142, 'Build the rule', 'RESERVE WATCH  /  VERSION 01',
'Return to the ontology builder. Match its property chips to the Workshop rule. Show reserveGap and threshold 500, then Create branch. Cut to a separate reviewer publishing the version. Hold on the permissions matrix and the audit entry. Keep actor identifiers outside the crop.',
'Restore the mechanical rhythm. Align each version and role cut to a downbeat.',
[(142,146,'We built the tools to change how the network works.'),
 (146,149,'Define an object. Write a reserve rule.'),
 (149,154,'A second person reviews the change. Every version leaves a trail.')]),
(154, 'The handoff', 'PURI  /  TRANSFER PLAN',
'Return explicitly to Puri and the original delay case. Show Review proposal, then the real state changes in the decision queue. Cut through submit, approval and dispatch. At 02:41 isolate 84m on the donor row. Freeze the road just before the hospital. No receipt yet.',
'The final ascent ends at precisely 02:44. Cut all music and effects together.',
[(154,157,'Back in Puri, the planner submits.'),
 (157,160,'A reviewer approves. Dispatch takes over.'),
 (160,164,'The truck needs eighty-four minutes. What happens before it arrives?')]),
(164, 'Thirty-two', 'PROJECTED UNMET DEMAND  /  4,336  →  32',
'At 02:44 cut to black. At 02:44.5 show 32, absolutely still. At 02:47 return to the authentic Unmet demand comparison and the grid from frame one. At 02:51 the receipt and execution history appear. Leave all 32 outlines empty.',
'Three seconds of silence behind the voice. A lone clock returns at 02:47. No impact under thirty-two.',
[(164.5,166.5,'Thirty-two.'),
 (167,170,'That’s the demand we still can’t meet.'),
 (170,174,'You can refill a shelf. You can’t rewind the clock.')]),
(174, 'The signature', 'CONTINUUM  /  INDIA',
'Pull straight out from the facility to the national network. Resolve the facility ring to the original Continuum orbit mark at 02:56. Cut to the wordmark. Hold through the last frame, with no extra text or URL.',
'Resolve D–A–D in the upper register. Fade the tail completely by 03:00.',
[(174,176,'Continuum.'),
 (176,179,'See the gap while there’s still time.')])
]
def clock(t,precision=False):
    sec=int(t)
    return f'{sec//60:02d}:{sec%60:02d}'+('.5' if precision and t%1 else '')
def srt(t):
    return f'00:{clock(t)},{int(t%1*1000):03d}'
def write(name,body):
    (HERE/name).write_text(body.rstrip()+'\n',encoding='utf-8')
def build():
    items=[]
    paragraphs=[]
    captions=[]
    script=['# THIRTY-TWO','**CONTINUUM INDIA   /   03:00   /   24 fps   /   4,320 frames**',
            '*We built a digital twin of a national medical supply chain. The entire film comes down to what happens on one road in the first 84 minutes.*',
            '[Play the timed director’s cuebook](Cuebook.html) · [Score](Thirty-Two.mp3) · [Narration](Voiceover.txt) · [Captions](Thirty-Two.srt)',
            '## Direction',
            'Read this as a founder who knows the network by heart. An Indian English voice, close to the mic, controlled and conversational. Let the scale sound effortless. Ask the questions as if the person beside you could answer. Give the final number a full breath.',
            'Master in 16∶9 at 24 fps. Use near-black #090F14, warm white #F3F0E9 and one signal orange #FF783E. Preserve the app’s own blue and orange. Use Inter for speech-sized titles and a monospaced face for measurements. Keep the small DIGITAL TWIN · INDIA identifier on data shots. The map depicts directional flow. The results are projections within the twin.',
            'Use straight cuts on actions and short, deliberate pushes. Use a ring, a route and a grid of 32 capsule outlines as the three recurring shapes. At most one new number per shot. No borrowed logos, stock war footage or ornamental code.',
            'The original stereo cue runs at 120 BPM in 4/4. Every two seconds is a bar. The indicated score moves are in the track. Keep the instrumental 12–16 dB under speech and aim for a final web mix near −14 LUFS integrated with true peaks below −1 dBTP.']
    for i,(a,name,title,image,sound,lines) in enumerate(scenes):
        b=scenes[i+1][0] if i+1<len(scenes) else 180
        vo=' '.join(l[2] for l in lines)
        paragraphs.append(vo)
        items.append(dict(start=a,end=b,name=name,card=title,image=image,sound=sound,lines=lines))
        script.extend([f'## {clock(a)}–{clock(b)}  /  {name}',f'> {vo}',f'**{title}**',image,'*Sound.* '+sound])
        for start,stop,words in lines:
            assert a<=start<stop<=b
            # Split long sentences on a nearby word boundary to retain two subtitle lines.
            words=re.sub('four thousand three hundred and thirty-six','4,336',words)
            words=words.replace('seven hundred and sixty-nine','769').replace('GLM Five','GLM 5').replace('Chronos Three','Chronos-3')
            wrapped=textwrap.wrap(words, width=43,break_on_hyphens=False)
            if len(wrapped)>2:
                raise ValueError(words)
            captions.append(f'{len(captions)+1}\n{srt(start)} --> {srt(stop)}\n'+'\n'.join(wrapped))
    write('Script.md','\n\n'.join(script))
    write('Voiceover.txt','\n\n'.join(paragraphs))
    write('Thirty-Two.srt','\n\n'.join(captions))
    html=(HERE/'cuebook.template.html').read_text(encoding='utf-8').replace('/*CUES*/',json.dumps(items,ensure_ascii=False))
    score=base64.b64encode((HERE/'Thirty-Two.mp3').read_bytes()).decode()
    write('Cuebook.html',html.replace('src="Thirty-Two.mp3"',f'src="data:audio/mpeg;base64,{score}"'))
    operator=(HERE/'operator.template.md').read_text(encoding='utf-8')
    for title in ('Network','Inventory','Allocation','Decisions','Cold chain','Forecast lab','Planner','Explorer','Lineage','Ontology','Workshop','Governance'):
        operator=operator.replace('[[%s]]'%title,'[%s](https://d13hnuwq6v4r9u.cloudfront.net/?view=%s&state=21&district=369&site=FAC-369-001&sku=AMX500)'%(title,quote(title)))
    assert '[[' not in operator
    write('Operator.md',operator)
    public=['Script.md','Voiceover.txt','Thirty-Two.srt','Cuebook.html','Thirty-Two.mp3']
    with zipfile.ZipFile(HERE/'Continuum-Film.zip','w',zipfile.ZIP_DEFLATED) as z:
        for name in public:
            z.write(HERE/name, name)
    print(len(items),'chapters,',len(captions),'captions,',len(' '.join(paragraphs).split()),'written words')
if __name__=='__main__':
    build()
