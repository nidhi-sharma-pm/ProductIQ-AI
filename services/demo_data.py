"""Build public, hand-authored fictional datasets; never read private CSVs.

Run explicitly: uv run python -m services.demo_data
The only writes are generated CSVs/manifest inside demo_data/.
"""
import hashlib
import json
from pathlib import Path
import pandas as pd
from services.preprocessing import clean_cfpb,clean_banking77

DEMO_ROOT=Path(__file__).resolve().parents[1]/'demo_data'


def complaint_examples():
    records=[]
    for month,count in enumerate([8,12,16,20,24,16],1):
        for number in range(count):
            index=len(records)
            date=f'2026-{month:02}-{5+number%20:02}'
            records.append({'Date received':date,'Product':'Fictional payment account','Sub-product':'Synthetic demo service',
             'Issue':['Payment status unclear','Transaction details difficult to find','Refund timeline unclear'][index%3],
             'Sub-issue':['Status visibility','Receipt download','Timeline explanation',None][index%4],
             'Company public response':None,'Company':['Example Ledger Co','Demo Harbor Finance'][index%2],
             'State':['CA','NY','TX','WA','DC',None][index%6],'ZIP code':'00000','Tags':None,'Submitted via':['Web','Phone'][index%2],
             'Date sent to company':date,'Company response to consumer':['Closed with explanation','Closed with monetary relief','In progress'][index%3],
             'Timely response?':'No' if index%11==0 else 'Yes','Complaint ID':f'SYN-C-{index+1:05}'})
    return pd.DataFrame(records,dtype='string')


def query_examples():
    # These phrases were authored for this demo, not sampled from BANKING77.
    examples={
      'card_arrival':['Where can I check the status of my fictional demo card?','My example card has not arrived yet.','I need tracking for the synthetic card delivery.','How can I report a missing example card shipment?'],
      'card_delivery_estimate':['What is the estimated arrival date for a demo card?','How many days should the fictional card delivery take?','Can I see an expected delivery window in this example?','When should I expect my synthetic replacement card?'],
      'request_refund':['I want to request a refund for a fictional purchase.','How do I start an example refund request?','Please show me the steps to refund this demo order.','Can I request a return payment in this synthetic scenario?'],
      'Refund_not_showing_up':['Where can I see the status of my example refund?','The fictional refund has not appeared in the demo balance.','How can I check a pending synthetic refund?','My example refund is still missing from the transaction list.'],
      'pending_transfer':['Why is the fictional transfer still pending?','Where can I check my example bank transfer status?','The synthetic transfer has not completed yet.','How can I see the next step for a pending demo transfer?'],
      'card_payment_fee_charged':['Why does this fictional card payment include a fee?','Can I see an explanation of the example payment charge?','Where are the demo card payment fees explained?','The synthetic transaction shows a fee I do not understand.'],
    }
    return pd.DataFrame([(text,label) for label,queries in examples.items() for text in queries],columns=['text','category'],dtype='string')


def build_demo_files(output_dir=DEMO_ROOT):
    output_dir=Path(output_dir)
    output_dir.mkdir(parents=True,exist_ok=True)
    frames={'complaints_cleaned.csv':clean_cfpb(complaint_examples()),'queries_cleaned.csv':clean_banking77(query_examples())}
    manifest={'schema_version':1,'origin':'Hand-authored synthetic examples. No private or real customer data was used.','datasets':{}}
    for name,frame in frames.items():
        target=output_dir/name
        frame.to_csv(target,index=False,lineterminator='\n',encoding='utf-8')
        manifest['datasets'][name]={'rows':len(frame),'columns':len(frame.columns),'sha256':hashlib.sha256(target.read_bytes()).hexdigest()}
    (output_dir/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    return manifest


if __name__=='__main__':
    result=build_demo_files()
    print('Synthetic demo datasets created:',', '.join(result['datasets']))
