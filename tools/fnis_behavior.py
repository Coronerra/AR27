"""Writes the FNIS behavior graph (FNIS_<mod>_Behavior.hkx source XML) for a list of basic looping animations.

Pandora (and FNIS/Nemesis) only register a human FNIS animation list when the mod also ships
meshes/actors/character/behaviors/FNIS_<mod>_Behavior.hkx: that graph holds the states that play the clips; the
engine merges a reference to it into the character behavior. FNIS for Modders normally generates it. This writes the
same structure FNIS writes for "b -AVbHumanoidFootIKDisable <event> <file>.hkx" lines (no triggers, looping), checked
byte for byte against an FNIS-generated file (docs/ACTING-VP-LOG.md #32). Convert the XML with hkxc (-v amd64).

    python fnis_behavior.py MODNAME OUT.xml EVENT=FILE.hkx [EVENT=FILE.hkx ...]
"""
import sys

BASE_EVENTS = ["IdleForceDefaultState", "AnimObjectUnequip", "AnimObjLoad", "AnimObjDraw", "HeadTrackingOff",
               "HeadTrackingOn", "StartAnimatedCamera", "EndAnimatedCamera", "IdleChairSitting", "IdleChairGetUp",
               "FNISreserve1"]
VARIABLES = [("bAnimationDriven", "VARIABLE_TYPE_BOOL"), ("IsFNIS", "VARIABLE_TYPE_INT32"),
             ("bHumanoidFootIKDisable", "VARIABLE_TYPE_BOOL")]
EV_HEADTRACK_OFF, EV_HEADTRACK_ON = 4, 5
VAR_ANIM_DRIVEN, VAR_FOOT_IK = 0, 2


def _ref(n):
    return f"#{n:04d}"


def _obj(n, cls, sig, body):
    return f'\t\t<hkobject name="{_ref(n)}" class="{cls}" signature="{sig}">\n{body}\t\t</hkobject>\n\n'


def _p(name, value, ind=3):
    return "\t" * ind + f'<hkparam name="{name}">{value}</hkparam>\n'


def _event_array(event_id):
    return ('\t\t\t<hkparam name="events" numelements="1">\n\t\t\t\t<hkobject>\n'
            f'{_p("id", event_id, 5)}{_p("payload", "null", 5)}\t\t\t\t</hkobject>\n\t\t\t</hkparam>\n')


def _state_machine(name, start, states, wildcard):
    s = (_p("variableBindingSet", "null") + _p("userData", 0) + _p("name", name)
         + '\t\t\t<hkparam name="eventToSendWhenStateOrTransitionChanges">\n\t\t\t\t<hkobject>\n'
         + _p("id", -1, 5) + _p("payload", "null", 5) + "\t\t\t\t</hkobject>\n\t\t\t</hkparam>\n"
         + _p("startStateChooser", "null") + _p("startStateId", start) + _p("returnToPreviousStateEventId", -1)
         + _p("randomTransitionEventId", -1) + _p("transitionToNextHigherStateEventId", -1)
         + _p("transitionToNextLowerStateEventId", -1) + _p("syncVariableIndex", -1)
         + _p("wrapAroundStateId", "false") + _p("maxSimultaneousTransitions", 32)
         + _p("startStateMode", "START_STATE_MODE_DEFAULT")
         + _p("selfTransitionMode", "SELF_TRANSITION_MODE_NO_TRANSITION"))
    s += f'\t\t\t<hkparam name="states" numelements="{len(states)}">\n\t\t\t\t{" ".join(_ref(x) for x in states)}\n\t\t\t</hkparam>\n'
    return s + _p("wildcardTransitions", _ref(wildcard))


def _state_info(name, sid, gen, enter, exit_):
    return (_p("variableBindingSet", "null") + '\t\t\t<hkparam name="listeners" numelements="0"></hkparam>\n'
            + _p("enterNotifyEvents", enter) + _p("exitNotifyEvents", exit_) + _p("transitions", "null")
            + _p("generator", _ref(gen)) + _p("name", name) + _p("stateId", sid) + _p("probability", "1.000000")
            + _p("enable", "true"))


def behavior_xml(mod, anims):
    """mod: FNIS mod name (the animations folder); anims: [(event, file.hkx)] played looping, foot IK off."""
    n = len(anims)
    assert n >= 1
    out = ['<?xml version="1.0" encoding="ascii"?>\n'
           '<hkpackfile classversion="8" contentsversion="hk_2010.2.0-r1" toplevelobject="#0001">\n\n'
           '\t<hksection name="__data__">\n\n']
    out.append(_obj(7, "hkbStateMachineEventPropertyArray", "0xb07b4388", _event_array(EV_HEADTRACK_OFF)))
    out.append(_obj(8, "hkbStateMachineEventPropertyArray", "0xb07b4388", _event_array(EV_HEADTRACK_ON)))
    states = []
    for i, (event, hkx) in enumerate(anims):
        st = 6 if i == 0 else 8 + 5 * i
        mg = 9 if i == 0 else st + 1
        mod_, bind, clip = mg + 1, mg + 2, mg + 3
        states.append(st)
        b = '\t\t\t<hkparam name="bindings" numelements="2">\n'
        for path, var in (("bIsActive0", VAR_FOOT_IK), ("bIsActive1", VAR_ANIM_DRIVEN)):
            b += ("\t\t\t\t<hkobject>\n" + _p("memberPath", path, 5) + _p("variableIndex", var, 5)
                  + _p("bitIndex", -1, 5) + _p("bindingType", "BINDING_TYPE_VARIABLE", 5) + "\t\t\t\t</hkobject>\n")
        b += "\t\t\t</hkparam>\n" + _p("indexOfBindingToEnable", -1)
        out.append(_obj(bind, "hkbVariableBindingSet", "0x338ad4ff", b))
        m = _p("variableBindingSet", _ref(bind)) + _p("userData", 2) + _p("name", f"{event}_IsActive") + _p("enable", "true")
        for k in range(5):
            m += _p(f"bIsActive{k}", "false") + _p(f"bInvertActive{k}", "false")
        out.append(_obj(mod_, "BSIsActiveModifier", "0xb0fde45a", m))
        base = hkx[:-4] if hkx.lower().endswith(".hkx") else hkx
        c = (_p("variableBindingSet", "null") + _p("userData", 0) + _p("name", f"{mod}_{base}")
             + _p("animationName", f"Animations\\{mod}\\{hkx}") + _p("triggers", "null")
             + _p("cropStartAmountLocalTime", "0.000000") + _p("cropEndAmountLocalTime", "0.000000")
             + _p("startTime", "0.000000") + _p("playbackSpeed", "1.000000") + _p("enforcedDuration", "0.000000")
             + _p("userControlledTimeFraction", "0.000000") + _p("animationBindingIndex", -1)
             + _p("mode", "MODE_LOOPING") + _p("flags", 0))
        out.append(_obj(clip, "hkbClipGenerator", "0x333b85b9", c))
        g = (_p("variableBindingSet", "null") + _p("userData", 1) + _p("name", f"{event}_MG")
             + _p("modifier", _ref(mod_)) + _p("generator", _ref(clip)))
        out.append(_obj(mg, "hkbModifierGenerator", "0x1f81fae6", g))
        out.append(_obj(st, "hkbStateMachineStateInfo", "0xed7f9d0",
                        _state_info(event, i, mg, _ref(7), _ref(8))))
    last_clip = 5 * n + 7
    trans, blend, empty, gdata, vset, sdata = (last_clip + k for k in range(1, 7))
    out.append(_obj(blend, "hkbBlendingTransitionEffect", "0xfd8584fe",
                    _p("variableBindingSet", "null") + _p("userData", 0) + _p("name", "FNIS_06sec_BlendTransition")
                    + _p("selfTransitionMode", "SELF_TRANSITION_MODE_CONTINUE_IF_CYCLIC_BLEND_IF_ACYCLIC")
                    + _p("eventMode", "EVENT_MODE_PROCESS_ALL") + _p("duration", "0.600000")
                    + _p("toGeneratorStartTimeFraction", "0.000000") + _p("flags", "FLAG_IGNORE_FROM_WORLD_FROM_MODEL")
                    + _p("endMode", "END_MODE_NONE") + _p("blendCurve", "BLEND_CURVE_SMOOTH")))
    t = f'\t\t\t<hkparam name="transitions" numelements="{n}">\n'
    interval = ("\t\t\t\t\t\t<hkobject>\n" + _p("enterEventId", -1, 7) + _p("exitEventId", -1, 7)
                + _p("enterTime", "0.000000", 7) + _p("exitTime", "0.000000", 7) + "\t\t\t\t\t\t</hkobject>\n")
    for i in range(n):
        t += ("\t\t\t\t<hkobject>\n"
              + '\t\t\t\t\t<hkparam name="triggerInterval">\n' + interval + "\t\t\t\t\t</hkparam>\n"
              + '\t\t\t\t\t<hkparam name="initiateInterval">\n' + interval + "\t\t\t\t\t</hkparam>\n"
              + _p("transition", _ref(blend), 5) + _p("condition", "null", 5)
              + _p("eventId", len(BASE_EVENTS) + i, 5) + _p("toStateId", i, 5) + _p("fromNestedStateId", 0, 5)
              + _p("toNestedStateId", 0, 5) + _p("priority", 0, 5)
              + _p("flags", "FLAG_DISABLE_CONDITION|FLAG_IS_GLOBAL_WILDCARD|FLAG_IS_LOCAL_WILDCARD", 5)
              + "\t\t\t\t</hkobject>\n")
    t += "\t\t\t</hkparam>\n"
    out.append(_obj(trans, "hkbStateMachineTransitionInfoArray", "0xe397b11e", t))
    out.append(_obj(5, "hkbStateMachine", "0x816c1dcb", _state_machine("FNISIdlesBehavior", 0, states, trans)))
    out.append(_obj(4, "hkbStateMachineStateInfo", "0xed7f9d0", _state_info("FNISIdles", 0, 5, "null", "null")))
    out.append(_obj(empty, "hkbStateMachineTransitionInfoArray", "0xe397b11e",
                    '\t\t\t<hkparam name="transitions" numelements="0"></hkparam>\n'))
    out.append(_obj(3, "hkbStateMachine", "0x816c1dcb", _state_machine("FNIS_RootBehavior", 0, [4], empty)))
    v = f'\t\t\t<hkparam name="wordVariableValues" numelements="{len(VARIABLES)}">\n'
    v += "".join("\t\t\t\t<hkobject>\n" + _p("value", 0, 5) + "\t\t\t\t</hkobject>\n" for _ in VARIABLES)
    v += ('\t\t\t</hkparam>\n\t\t\t<hkparam name="quadVariableValues" numelements="0"></hkparam>\n'
          '\t\t\t<hkparam name="variantVariableValues" numelements="0"></hkparam>\n')
    out.append(_obj(vset, "hkbVariableValueSet", "0x27812d8d", v))
    events = BASE_EVENTS + [e for e, _ in anims]
    s = f'\t\t\t<hkparam name="eventNames" numelements="{len(events)}">\n'
    s += "".join(f"\t\t\t\t<hkcstring>{e}</hkcstring>\n" for e in events) + "\t\t\t</hkparam>\n"
    s += ('\t\t\t<hkparam name="attributeNames" numelements="1">\n\t\t\t\t<hkcstring>AttrWM</hkcstring>\n'
          '\t\t\t</hkparam>\n')
    s += f'\t\t\t<hkparam name="variableNames" numelements="{len(VARIABLES)}">\n'
    s += "".join(f"\t\t\t\t<hkcstring>{name}</hkcstring>\n" for name, _ in VARIABLES) + "\t\t\t</hkparam>\n"
    s += '\t\t\t<hkparam name="characterPropertyNames" numelements="0"></hkparam>\n'
    out.append(_obj(sdata, "hkbBehaviorGraphStringData", "0xc713064e", s))
    d = '\t\t\t<hkparam name="attributeDefaults" numelements="1">\n\t\t\t\t0.000000\n\t\t\t</hkparam>\n'
    d += f'\t\t\t<hkparam name="variableInfos" numelements="{len(VARIABLES)}">\n'
    for _, typ in VARIABLES:
        d += ('\t\t\t\t<hkobject>\n\t\t\t\t\t<hkparam name="role">\n\t\t\t\t\t\t<hkobject>\n'
              + _p("role", "ROLE_DEFAULT", 7) + _p("flags", 0, 7) + "\t\t\t\t\t\t</hkobject>\n\t\t\t\t\t</hkparam>\n"
              + _p("type", typ, 5) + "\t\t\t\t</hkobject>\n")
    d += "\t\t\t</hkparam>\n" + '\t\t\t<hkparam name="characterPropertyInfos" numelements="0"></hkparam>\n'
    d += f'\t\t\t<hkparam name="eventInfos" numelements="{len(events)}">\n'
    d += "".join("\t\t\t\t<hkobject>\n" + _p("flags", 0, 5) + "\t\t\t\t</hkobject>\n" for _ in events)
    d += ("\t\t\t</hkparam>\n" + '\t\t\t<hkparam name="wordMinVariableValues" numelements="0"></hkparam>\n'
          + '\t\t\t<hkparam name="wordMaxVariableValues" numelements="0"></hkparam>\n'
          + _p("variableInitialValues", _ref(vset)) + _p("stringData", _ref(sdata)))
    out.append(_obj(gdata, "hkbBehaviorGraphData", "0x95aca5d", d))
    out.append(_obj(2, "hkbBehaviorGraph", "0xb1218f86",
                    _p("variableBindingSet", "null") + _p("userData", 0) + _p("name", "FNISBehavior.hkb")
                    + _p("variableMode", "VARIABLE_MODE_DISCARD_WHEN_INACTIVE") + _p("rootGenerator", _ref(3))
                    + _p("data", _ref(gdata))))
    out.append(_obj(1, "hkRootLevelContainer", "0x2772c11e",
                    '\t\t\t<hkparam name="namedVariants" numelements="1">\n\t\t\t\t<hkobject>\n'
                    + _p("name", "hkbBehaviorGraph", 5) + _p("className", "hkbBehaviorGraph", 5)
                    + _p("variant", _ref(2), 5) + "\t\t\t\t</hkobject>\n\t\t\t</hkparam>\n"))
    out.append("\t</hksection>\n\n</hkpackfile>\n")
    return "".join(out)


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    pairs = [a.split("=", 1) for a in sys.argv[3:]]
    with open(sys.argv[2], "w", encoding="ascii", newline="\n") as f:
        f.write(behavior_xml(sys.argv[1], [(e, h) for e, h in pairs]))
