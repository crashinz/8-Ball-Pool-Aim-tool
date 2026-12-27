"""Distinguish sampled cover from a legal but still exposed safety."""


def combine(replies):
    if not replies:return None
    worst=max(replies,key=lambda r:r['threat_score'])
    known=all('direct_contact_balls' in r for r in replies)
    direct=sorted({n for r in replies for n in r.get('direct_contact_balls',[])})
    return dict(worst,sampled_leaves=len(replies),sampled_contact_balls=direct,
        sampled_contact_known=known,sampled_no_direct_contact=known and not direct,
        sampled_exposed_leaves=sum(bool(r.get('direct_contact_balls')) for r in replies),
        sampled_clear_pots_max=max(r.get('clear_pots',0) for r in replies),
        sampled_bank_pots_max=max(r.get('bank_pots',0) for r in replies))


def label(reply):
    hidden=reply.get('sampled_no_direct_contact',reply.get('no_direct_contact',False))
    return 'snooker attempt' if hidden else 'limited safety'


def contact_text(reply):
    if reply.get('sampled_contact_known') is False:return 'Opponent contact access unconfirmed'
    direct=reply.get('sampled_contact_balls',reply.get('direct_contact_balls'))
    if direct is None:return 'Opponent contact access unconfirmed'
    if direct:return 'Opponent may still hit '+', '.join('#'+str(n) for n in sorted(direct))
    return 'No direct opponent hit in checked leaves' if reply.get('sampled_leaves') else 'No direct opponent hit found'


def reply_text(reply):
    pots=reply.get('sampled_clear_pots_max',reply.get('clear_pots',0))
    return contact_text(reply)+f'; up to {pots} direct pot route'+('s' if pots!=1 else '')+'. Banks/kicks/spin may escape.'
