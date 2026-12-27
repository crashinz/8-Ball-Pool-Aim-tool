"""Passive transfer between normal travel and roll at a cushion."""
import math


def normal_response(velocity, roll, restitution, retention, angle_in, angle_out):
    # A solid sphere's rotational energy uses I/(m*r*r) = 2/5.
    # Rotate in energy-normalized coordinates, contract, and rotate back.
    # Restitution/retention in [0,1] cannot add kinetic energy.
    inertia = math.sqrt(.4)
    spin = roll*inertia
    c, s = math.cos(angle_in), math.sin(angle_in)
    travel, rotation = c*velocity-s*spin, s*velocity+c*spin
    travel *= -restitution
    rotation *= retention
    c, s = math.cos(angle_out), math.sin(angle_out)
    outgoing = c*travel-s*rotation
    outgoing_roll = (s*travel+c*rotation)/inertia
    # Extreme, uncalibrated spin must not send a resolved impact into the rail.
    # Changing only the sign preserves the same passive energy bound.
    if velocity*outgoing > 0:
        outgoing = -outgoing
    return outgoing, outgoing_roll
