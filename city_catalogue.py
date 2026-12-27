"""Plain descriptions for configured cities, without enabling untested entries."""
from city_catalogue_data import CATALOGUE,BY_NAME,AUTOMATIC_CITIES

RULES={2:'All-in match; win two games; call the 8-ball pocket.',
       3:'Standard 8-ball.',4:'Call the 8-ball pocket.',
       5:'Call pockets for assigned balls and the 8 ball.',
       6:'Cushion-shot requirement for the 8 ball; pocket calls apply.',
       11:'8-ball without guidelines; pocket calls apply.',
       12:'9-ball; selectable stakes.',13:'9-ball with pocket calls; selectable stakes.',
       14:'Pro membership; cushion-shot requirement for the 8 ball; pocket calls apply.'}


def fee_text(row):
    if row['fee_kind']=='all-in':return 'All-in stake'
    if row['fee_kind']=='selected-stake':return 'Choose stake in game'
    return f"{row['fee']:,} coins per entry"


def option_text(row):
    state='' if row['name'] in AUTOMATIC_CITIES else ' — not ready'
    return f"{row['name']} — {fee_text(row)}{state}"


def description(name):
    row=BY_NAME[name]
    ready=('Automatic entry supported with background or native mouse control.' if name in AUTOMATIC_CITIES else
           'Listed for future support. Automatic entry is not ready.')
    mode='No guidelines. ' if row['code']=='M20' else ''
    return f"{ready}\n{mode}{RULES[row['description_id']]}\nGame availability and current fees must be confirmed on the live city card."
