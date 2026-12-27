"""Find an early failing sample; only reference physics can confirm rejection.

Passing these probes never certifies a candidate. The full existing validator
still checks all accepted shots, including positions and opponent replies.
"""
from search_physics import rejection_probe,record_precheck


def rejects(args,samples,matches,near_cases,reference,stop):
    probe=rejection_probe(reference)
    if probe is None:return False
    counts={'candidates':1,'proposals':0,'reference_checks':0,'confirmed_rejects':0,'disagreements':0}
    def confirmed(case):
        if stop():return True
        result=reference(**case);counts['reference_checks']+=1
        if not matches(result):
            counts['confirmed_rejects']+=1
            return True
        counts['disagreements']+=1
        return False
    try:
        bases=[]
        for power,side,top,check_position in samples:
            if stop():return True
            if not 0<power<=100:return False  # The ordinary validator handles invalid inputs.
            case=dict(args,power=power,side=side,top=top,spin_trial=True)
            result=probe(**case);counts['proposals']+=1
            if result is None:return False
            if not matches(result) and confirmed(case):return True
            if check_position:bases.append((case,result))
        for case,base in bases:
            reference_base=None
            for index,near in enumerate(near_cases(case,base)):
                if stop():return True
                result=probe(**near);counts['proposals']+=1
                if result is None:return False
                if matches(result):continue
                if stop():return True
                if reference_base is None:
                    reference_base=reference(**case);counts['reference_checks']+=1
                    if not matches(reference_base):
                        counts['confirmed_rejects']+=1
                        return True
                # The adaptive aim margin comes from the REFERENCE base.
                # A compiled base may differ; it supplies no rejection authority.
                actual=list(near_cases(case,reference_base))[index]
                if confirmed(actual):return True
        return False
    finally:record_precheck(counts)
