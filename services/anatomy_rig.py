"""Atlas-specific kinematic tree. Angles are illustrative envelopes, not clinical ROM."""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Joint:
    parent: str
    child: str
    group: str
    limits: tuple
    axis: tuple
    pivot: tuple | None
    extras: tuple


JOINTS = {}
PARENT = {}
X = (1, 0, 0)
BACK = (-1, 0, 0)
DIGITS = "first second third fourth fifth".split()


def link(key, parent, child, group, limits, axis=X, pivot=None, extras=()):
    JOINTS[key] = Joint(parent, child, group, limits, axis, pivot, extras)
    PARENT[child] = parent


def limb(side, sign):
    def add(key, parent, child, group, limits, axis=X, pivot=None, extras=()):
        if pivot:
            pivot = (pivot[0]*sign, *pivot[1:])
        link(key + side, parent + side if parent not in ("Sacrum", "Manubrium of sternum") else parent,
             child + side, group, limits, axis, pivot, tuple(n + side for n in extras))

    add("Knee", "Femur", "Tibia", "Knee joint", (0, 120), X, (78, 35, 453), ("Fibula", "Patella"))
    PARENT["Patella"+side] = "Tibia"+side
    add("Hip", "Hip bone", "Femur", "Hip joint", (-10, 110), BACK, (56, 6, 862))
    add("Ankle", "Tibia", "Talus", "Ankle joint", (-20, 40), (.94, .34*sign, 0), (75.8, 40, 72.3), ("Fibula",))
    add("Elbow", "Humerus", "Ulna", "Elbow joint", (0, 135), (-.99, -.04*sign, -.13*sign), (216.7, 31.5, 1101), ("Radius",))
    add("Shoulder", "Scapula", "Humerus", "Glenohumeral joint", (-30, 90), (-.98, .01*sign, -.18*sign), (164.6, 22.3, 1389.8))
    add("Wrist", "Radius", "Lunate bone", "Radiocarpal joint", (-60, 65), (-.99, .04*sign, -.12*sign), (263, -17, 855), ("Ulna",))
    add("Forearm", "Ulna", "Radius", "Distal radio-ulnar joint", (0, 75),
        (-.04, .19*sign, .98*sign), (246, -12, 860))
    add("Sternoclavicular", "Manubrium of sternum", "Clavicle", "Sternoclavicular joint", (-5, 15), (0,-sign,0))
    add("Acromioclavicular", "Clavicle", "Scapula", "Acromioclavicular joint", (-5, 5), (0,sign,0))
    add("Sacroiliac", "Sacrum", "Hip bone", "Sacro-iliac joint", (-1, 1))
    add("Tibiofibular", "Tibia", "Fibula", "Superior tibiofibular joint", (-1, 1))
    add("Subtalar", "Talus", "Calcaneus", "Subtalar joint", (-8, 15), (0,sign,0))
    for proximal, distal, group in (
        ("Calcaneus", "Cuboid", "Calcaneocuboid"),
        ("Calcaneus", "Navicular", "Talocalcaneonavicular"),
        ("Navicular bone", "Medial cuneiform", "Cuneonavicular"),
        ("Medial cuneiform bone", "Intermediate cuneiform", "Intercuneiform"),
        ("Intermediate cuneiform bone", "Lateral cuneiform", "Intercuneiform"),
        ("Lunate bone", "Scaphoid", "Intercarpal"),
        ("Lunate bone", "Triquetrum", "Intercarpal"),
        ("Triquetrum bone", "Pisiform", "Pisiform"),
        ("Lunate bone", "Capitate", "Intercarpal"),
        ("Capitate bone", "Hamate", "Intercarpal"),
        ("Scaphoid bone", "Trapezium", "Intercarpal"),
        ("Scaphoid bone", "Trapezoid", "Intercarpal"),
    ):
        suffix = " joints" if group in ("Intercarpal", "Intercuneiform") else " joint"
        add(distal, proximal, distal+" bone", group+suffix, (-3, 3))
    for i, digit in enumerate(DIGITS):
        for hand in (True, False):
            end = "hand" if hand else "foot"
            bases = (("Trapezium", "Trapezoid", "Capitate", "Hamate", "Hamate") if hand else
                     ("Medial cuneiform", "Intermediate cuneiform", "Lateral cuneiform", "Cuboid", "Cuboid"))
            meta = digit.capitalize() + (" metacarpal" if hand else " metatarsal") + " bone"
            label = end.capitalize() + " " + str(i+1) + " "
            axis = (-.86, .5*sign, 0) if hand else X
            add(label+"base", bases[i]+" bone", meta, "Carpometacarpal joints" if hand else "Tarsometatarsal joints",
                (-5, 25) if hand and not i else (-2, 3), axis)
            if not hand and not i:
                PARENT["Sesamoid bones of foot"+side] = meta+side
            parent = meta
            for j, level in enumerate(("Proximal", "Middle", "Distal")):
                if not i and j == 1:
                    continue
                child = f"{level} phalanx of {digit} finger of {end}"
                group = ("Metacarpophalangeal joints" if hand else "Metatarsophalangeal joints")
                if j:
                    group = "Interphalangeal joints of " + end
                limits = ((0, (50 if not i else 85, 95, 65)[j]) if hand else
                          ((-40, 25) if not j else (0, 30)))
                add(label+level, parent, child, group, limits, axis)
                parent = child
    for i, word in enumerate(DIGITS + "sixth seventh eighth ninth tenth eleventh twelfth".split(), 1):
        rib = word.capitalize()+" rib"+side
        link("Rib "+str(i)+side, f"Vertebra T{i}", rib, "Costovertebral joints", (-2, 3), BACK)
        if i <= 10:
            PARENT["Costal cartilage of "+word+" rib"+side] = rib
    link("Arytenoid"+side, "Cricoid cartilage", "Arytenoid cartilage"+side, "Crico-arythenoid joint",
         (-3, 3), (0,0,sign))
    PARENT["Corniculate cartilage"+side] = "Arytenoid cartilage"+side


limb(".l", 1)
limb(".r", -1)
link("Jaw", "Temporal bone.l", "Mandible", "Temporomandibular joint", (0, 24), X, (0, -7, 1575),
     ("Temporal bone.r",))
parent = "Sacrum"
for section, count, limit in (("L", 5, 5), ("T", 12, 2), ("C", 7, 4)):
    for number in range(count, 0, -1):
        level = f"{section}{number}"
        name = {"C1": "Atlas (C1)", "C2": "Axis (C2)"}.get(level, "Vertebra "+level)
        link(level, parent, name, "Joints of vertebral column", (-limit, limit))
        parent = name
link("Head", parent, "Occipital bone", "Joints of vertebral column", (-8, 8))
link("Coccyx", "Sacrum", "Coccyx", "Cartilaginous joints of pelvic girdle", (-2, 2))
link("Larynx", "Cricoid cartilage", "Thyroid cartilage", "Laryngeal joints", (-3, 3))
PARENT.update({"Manubrium of sternum": "Vertebra T2", "Body of sternum": "Manubrium of sternum",
               "Xiphoid process": "Body of sternum", "Hyoid bone": "Vertebra C3",
               "Cricoid cartilage": "Vertebra C6"})

# Additional axes use the same rest pivot and bone set as the primary motion.
SECONDARY = {}
for side, sign in ((".l", 1), (".r", -1)):
    for base, motion, axis, limits in (
        ("Hip", "abduction", (0, -sign, 0), (-20, 35)),
        ("Hip", "rotation", (0, 0, sign), (-30, 30)),
        ("Shoulder", "abduction", (0, -sign, 0), (-15, 90)),
        ("Shoulder", "rotation", (.18, .04*sign, -.98*sign), (-30, 30)),
        ("Wrist", "deviation", (0, -sign, 0), (-20, 15)),
    ):
        key = base+" "+motion+side
        SECONDARY[key] = base+side
        JOINTS[key] = replace(JOINTS[base+side], axis=axis, limits=limits)


def ancestors(name):
    while name is not None:
        yield name
        name = PARENT.get(name)
