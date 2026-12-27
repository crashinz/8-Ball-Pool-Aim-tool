"""Reject contact experiments fragile to the controller's accepted aim error."""
import math

AIM_TOLERANCE=.0015


def check(trial,target,numbers,propose,stop):
    from practice_runner import legal_contact
    cue=trial['cue'];distance=math.dist(cue,trial['aim']);tested=0
    if distance<=0:return False,tested
    angle=math.atan2(trial['aim'][1]-cue[1],trial['aim'][0]-cue[0])
    for offset in (-AIM_TOLERANCE,AIM_TOLERANCE):
        aim=(cue[0]+distance*math.cos(angle+offset),cue[1]+distance*math.sin(angle+offset))
        for power in (trial['power'],trial['power']-1):
            if stop():return False,tested
            result=propose(**dict(trial,aim=aim,power=power));tested+=1
            if (not result.complete or result.geometry_limited or result.first_hit!=target
                    or not legal_contact(result) or 'cue' in result.pockets
                    or any(numbers.get(k)==8 and numbers[target]!=8 for k in result.pockets)):
                return False,tested
    return True,tested
