"""Recover practice history only from the latest exactly matching settled rack."""
def previous_session(data,record):
    try:
        from engine_reference import BUILD
        if (data['build']!=BUILD or record['build']!=BUILD or data['status']!='stationary'
            or data['controls']['opponentCue']['gameMode']!=7
            or record['launch']['cueContext']['opponentCue']['gameMode']!=7
            or not record['session'] or record['started']>=data['at']):return None
        before=record['settled'];current=data['balls']
        if len(before)!=16 or len(current)!=16:return None
        keys=('address','index','number','state','type','radius','position','velocity','angular')
        if not all(all(a[k]==b[k] for k in keys) for a,b in zip(before,current)):return None
        if not all(b['state']==4 or (b['state']==1 and b['velocity']==[0,0] and b['angular']==[0,0,0]) for b in current):return None
        return record['session']
    except (KeyError,TypeError,ValueError):return None
