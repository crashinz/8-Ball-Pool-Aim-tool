"""Compare each ball's contact order without ordering unrelated events."""


def signature(events):
    streams={}
    for kind,at,ball,other in events:
        streams.setdefault(ball,[]).append((kind,other))
        if kind=='ball':streams.setdefault(other,[]).append((kind,ball))
    return {key:tuple(values) for key,values in streams.items()}
