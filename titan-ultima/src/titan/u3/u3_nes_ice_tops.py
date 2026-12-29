"""The tops of Ambrosia's mountains: rock and snow instead of a flat plain.

Serpent Isle leaves its wide mountains flat inside the ridge (436:0). It has the pictures
for more: 44 different ones among the frames of the shapes that its icy ridges are made
of, some of them never on its map. They are laid by how well their edges join, beginning
at the ridge, so that crests of snow and faces of rock run on from one to the next.
"""

from __future__ import annotations

__all__ = ["PIECES", "lay_tops"]

import numpy as np

from titan.u7.map import C_NUM_CHUNKS

Piece = tuple[int, int]
"""A shape and its frame, 8x8 tiles."""
Square = tuple[int, int]
"""Where a piece lies, across and down, in squares of 8x8 tiles."""

SQUARES = C_NUM_CHUNKS * 2

PIECES: tuple[tuple[int, int], ...] = (
    (436, 1),
    (436, 2),
    (436, 3),
    (436, 4),
    (436, 5),
    (436, 6),
    (436, 7),
    (436, 8),
    (436, 9),
    (436, 10),
    (436, 11),
    (436, 12),
    (437, 0),
    (437, 1),
    (437, 2),
    (437, 3),
    (437, 4),
    (437, 8),
    (437, 9),
    (437, 10),
    (437, 11),
    (444, 0),
    (444, 1),
    (444, 2),
    (444, 3),
    (444, 4),
    (444, 10),
    (444, 11),
    (448, 1),
    (448, 3),
    (448, 4),
    (448, 6),
    (448, 7),
    (448, 8),
    (448, 9),
    (448, 10),
    (448, 11),
    (466, 3),
    (466, 4),
    (466, 5),
    (466, 6),
    (466, 7),
    (466, 8),
    (466, 10),
)

SAME_PICTURE = {
    (437, 5): (436, 3),
    (437, 6): (436, 2),
    (437, 7): (436, 4),
    (444, 5): (436, 2),
    (444, 6): (436, 3),
    (444, 7): (436, 4),
    (444, 8): (437, 0),
    (444, 9): (437, 2),
    (448, 0): (436, 5),
    (448, 2): (436, 6),
    (448, 5): (436, 11),
    (466, 0): (437, 4),
    (466, 1): (436, 3),
    (466, 2): (436, 2),
    (466, 9): (436, 11),
    (466, 11): (436, 12),
}
"""Frames that look the same as one of :data:`PIECES`."""

# How rough the seam is between two pieces, in tenths of the usual step between two
# neighbouring pixels (in base 36): the row is the piece to the west or north, the column
# the one to the east or south, both in the order of PIECES. Measured in Serpent Isle's
# pictures; the joins of rock on its own map are mostly between 7 and 10.
_JOINS_EAST = (
    "fiathmjphkmlkijgiljkiihijfkkjohjmjjmmtllgmhk",
    "kixctpqpnniklkikrklhirlofkkhqovllnqsvdvwoovl",
    "lsivdzczpvsvttiifztnohshjlvfczesvvazbz56ptet",
    "ltlwczdzrwquwuhigzsnofskjlxidzctvwazaz99pvcu",
    "jpksev8tnqprpplhitpllfohijrh8tforqgwfvdbnqep",
    "ehsoqjs7klfghglfogeddnhmiefos7tifhwlznzzkltj",
    "mukvazczryrwvugidzumodugjmxgczatwx8z6z44pvau",
    "hoeq8tbtlqnpoofgcsmjkcodhiqebt9lpp8u7u45kp8m",
    "dfphijohji7fgfcbifh9dhffcdghohkhggnktgsskmki",
    "9bsjmbngcbf7bakgj9cd9i9kg9bnngoa79rbxiwxhhpa",
    "kvqz4zizrznwxwhfazvkm9thmkzpiz5twyjzhzffnz5u",
    "88zot6vo85ma86pjobejbn5sj79uvmw8b4z5znzzghw8",
    "gjmmdolmlmelkj6cdmkegejjdflglmfjlkgpikjkisek",
    "eikmdnlijkcgkjc7djjaffheeekelifihiglolnmjofj",
    "mskwbzezqwsuutijfzsnoeshjmwiezdsuwbzaz66puct",
    "iofr9ucumqnppoggctokkdnchirfcuanpqav8v67lpan",
    "giathmiohklmjiighkjjiihgjgkjiohjmjilmtkkhmhk",
    "eiojiljhjjagiifahghadhhecfjhjhihfijloinnlkjh",
    "abpgk9mfbcfbaaifhbbf8g9jg9ammemabaqatgsuddmb",
    "fpks5ugqnqgppofb9qogg8nejfqkgp7mpphvgreeir7n",
    "99qmp8qjb9ia98lhm9ahak7ni99pqisab6v9zlzzggsb",
    "inlqdsipkpimookbgrndign5iiqiipfmlpjvltijplfn",
    "dekhfghhefbdfdbcfedbcfee7ceghhheddhhihjkgjge",
    "kriubybxotptsrghdwqlnerfhkufbxbqtu9z7x66ntbr",
    "lritazbzpupttsghexrlnerfhluebzbqtu7z7x45otbr",
    "fiathmjphkmlkijgiljkiihijfkkjohjmjjmmtllgmhk",
    "jmklirjnopimnmddiolgjjmgfjo7jnjmmodrhohgnpjn",
    "jqgsawcwnrorrqghdvpjlepdhjsfcwaorsax8w66mrap",
    "isnz4ziypvmsutge9xsjl7qgliwniy5rtuhzgyeelx6s",
    "99ulq7qm89lb98njlccial7oj9brqls9c7w8zmzzefs9",
    "egqjiloikk8hhhcbhgi9eigecehhoilihhnmugsslnlj",
    "9aqjlamfbbe7b9jfj8bc9h8kf9bmmfn978qawhvwggo9",
    "98unq7rl85ka96milabhbl6qi89rrkt7b5w6zmzzehs7",
    "lrjsfzhzqupttrghhxsknkrjhmufhzhqtu8zfxcdqwhr",
    "hroy4zixpulsssge8vqjj8pfliunix6ptthzgveekv6q",
    "nuiuczdzrxrvvuhjfztmoftfimwgdzdsvw9z8z57qvdt",
    "9aqnm8ol98kba7lhicchbi7mi8apolp9c8s8xnxydfp9",
    "oupzfzgzwzvzzykkhzxqrixlnozkgzfwzzdzfzccszfy",
    "ecmmphmmeflgecojmfeidkdklddomlpehfrhuntuj6pf",
    "cfkngfjmdfkifeiifggkffenkbfnjlheiemgmnnn9jhf",
    "89zru6wo98ob87pjpbdkbo6tk8buwmy9d6z4zpzzghy9",
    "a8vpt6to77nc86pkpbdjcn6rj99ttnx8c5z4zpzzghw8",
    "dfphikohjj8gggcaigi9digfddghohkhggnkugsskmki",
    "9bsjmbngcbf7bakgj9cd9i9kg9bnngoa79rbxiwxhhpa",
)
_JOINS_SOUTH = (
    "ocznzozrzdzhhcwyggezgzfzlfczzhzdizzjjpuhdehd",
    "hiihiiiiihihigiiihgihiiihigiiiiiijjhhhihiiii",
    "doe8fdeedhfdgicege9ffdieegheepejdegejaejigij",
    "9z7h9n7d6r7prt79pkc8r7w8eosa7z7zr78rkkamvtuz",
    "fomgo7nimgnifhjmecbogkkmfehnntoljopgmhnjjifl",
    "lgyjzkzlvdzecersbcaziwbwhaetzkzbfzzihlqha7cb",
    "dwchdib6bnbjhm9cgfbcpbncehmcbqarkdcikhflnlkr",
    "mhzmzkzmydzgbesvbcazkxbyibewzmzbgzzjhnrib8db",
    "idtlvjumr7ujhcorhfcvfrirfgcsuhu9juxmgmndgfg9",
    "niznzmznzezgcfuxbcbzlzczjafyzozcgzziioukb8dc",
    "ltsftisipmt8mjmpmj7tkqipkljqswsp9twjncjpjjpp",
    "okzozpzqzfzhffyzeebznzdzkcfzzpzdjzznkqxkc9gd",
    "pdzqzoznzgzkk7vwjigzkyjzmj7xzlzhlzzkmqujjikh",
    "mhzlzkznzdzgedtvcdbzjzbzibdxzkzbhzzjiosia9cb",
    "cz8i9o6d8p6ppr76nkd8q7u7dor66z6xq99oikaktrsx",
    "kdxjzhykubydbcqsbbazhuavhactyhx9dzzgfjph98b9",
    "pcznzmzqzczigbuwffdzgxfykfbwzizcizzijotgeegc",
    "ikqgrgphngqegelnhg9rgnfohhenpjpgestjjijhgeig",
    "lfxkzjxkufygfeprffcyhuduheesxhxghzzigmogcagg",
    "hjsitjsnrftimgnrljat8qlqlkgrsptlitvmjklgjjol",
    "kevixhwksewdedprcdaxft9thbdrwfvcexzhhkog9adc",
    "lhuiwjvkrgvfegoqdecwjsathcgrvjvfgwzghlojbbff",
    "hkuiwguksfvi9fmp79bvjresh6fqumueiwxejlsjdb8e",
    "dmdefgefdeekiicdhecehejd8hidemdjkffighddjfij",
    "az8iam6f8p8sns6blid8r7v8bmrb6z7zt89olldmvsrz",
    "ocznzozrzdzhhcwyggezgzfzlfczzhzdizzjjpuhdehd",
    "fjngpcnhlfng8fjk77boklfmf7flnmmdgoqcigqkee8d",
    "az8h8m6b7q6pos69njc8q7u7dnra6z6zq68pkjbktrsz",
    "tizvzzzpzkzqpixznnkzpzlznnizz7zkrzzshzvcjlrk",
    "lgzlzlzoydzfdeuwddazjyczibexzkzcgzzkhnrib9ec",
    "odzoznzoz9zjgbvwfeezjygzjeaxzgz6kzzkiovhgef6",
    "ngzkzkzmxezfeesueeczixbyidewzjzcgzzgkmsib8fc",
    "kgykzjzlvezfgdqsddbzgvdwicdtzizffzzigmqgccgf",
    "mnpgsgpkokrgegmnecfrlphohdfnpqqkgsu8ngrpggek",
    "fglnnolileljjhhihhdljjjjehhilhlhjomn9mhaghkh",
    "iowmzhxntgxk6hpr56cypsjvh5hsxtwglzzemnzohe3g",
    "bz8i8o7c6r7qor77mjd8s7u6cnr77z5zq88pjkaktrsz",
    "hiihiiiiihiiigiihhgihiiihhgiiiiiijjhhhihiiii",
    "hjnnqpokngnnnhiklkeohmomflhloinlorqrdsg7jipl",
    "hzelgxeferfsztbfzucgpdwdgztfezeztghzjp5hwuzz",
    "nkznzozrzezhegxzdeczmzdzjbgzzozdjzzmjqvka8fd",
    "hfqgrgqhndqcedlnddbrfobogcdoqfpdcrsffhkf78fd",
    "odzozozozazjgbvxgfezjzgzkebyzfz7kzzlipvhfeg7",
    "ojznzmzozezgcfwyccbzmzczjafzzpzdhzzjjowlb8dd",
)

_SNOW_ON = (
    0.03,
    -0.29,
    1.46,
    0.47,
    1.58,
    -0.60,
    1.80,
    0.05,
    -0.42,
    -1.11,
    0.52,
    -1.41,
    -0.56,
    -0.62,
    1.84,
    0.74,
    0.25,
    -0.78,
    -1.33,
    0.55,
    -1.49,
    0.53,
    -0.83,
    1.73,
    0.59,
    -0.53,
    -0.71,
    1.67,
    1.36,
    -1.55,
    -0.10,
    -1.33,
    -1.44,
    0.53,
    1.38,
    0.20,
    0.51,
    -0.39,
    0.16,
    0.74,
    -0.68,
    -0.82,
    -0.40,
    -1.31,
)
"""How bright each piece is: more than 0 is mostly snow, less is mostly rock."""

_MORE_SNOW = 0.12
"""What snow is worth against a rough seam. It makes about half of the tops snow."""
_REPEATED = 0.6
"""What the same piece beside itself costs, and half of it two squares away."""
_ROUNDS = 500
_HOT, _COLD = 0.8, 0.016
_GROUPS = 5
"""Squares of one group are never within two of each other, so they can change at once."""

_BESIDE = ((-1, 0), (1, 0), (0, -1), (0, 1))
_NONE = len(PIECES)


def _costs(rows: tuple[str, ...]) -> np.ndarray:
    """The table of *rows*, and a last row and column for nothing there."""
    table = np.zeros((_NONE + 1, _NONE + 1))
    table[:_NONE, :_NONE] = [[int(cost, 36) / 10 for cost in row] for row in rows]
    return table


def lay_tops(ridge: dict[Square, Piece], tops: list[Square], seed: int) -> list[Piece]:
    """A piece for each of the squares *tops* inside *ridge*: the same for the same *seed*.
    The map wraps around."""
    if not tops:
        return []
    rng = np.random.default_rng(seed)
    number = {piece: index for index, piece in enumerate(PIECES)}
    number |= {piece: number[same] for piece, same in SAME_PICTURE.items()}
    laid = np.full((SQUARES, SQUARES), _NONE)
    for (x, y), piece in ridge.items():
        laid[y, x] = number[piece]
    across, down = np.array(tops).T
    laid[down, across] = rng.integers(_NONE, size=len(tops))

    east, south = _costs(_JOINS_EAST), _costs(_JOINS_SOUTH)
    snow = np.array([*_SNOW_ON, 0.0]) * _MORE_SNOW
    groups = []
    for group in range(_GROUPS):
        here = (across + 2 * down) % _GROUPS == group
        x, y = across[here], down[here]
        near = [
            ((y + dy * far) % SQUARES, (x + dx * far) % SQUARES)
            for far in (1, 2)
            for dx, dy in _BESIDE
        ]
        groups.append((y, x, near))

    # Simulated annealing: change pieces at random, for the worse less and less often.
    for step in range(_ROUNDS):
        heat = _HOT * (_COLD / _HOT) ** (step / _ROUNDS)
        for y, x, near in groups:
            around = [laid[square] for square in near]
            west_of, east_of, north_of, south_of = around[:4]

            def cost(piece: np.ndarray) -> np.ndarray:
                repeated = sum(
                    (piece == other) * (_REPEATED if index < 4 else _REPEATED / 2)
                    for index, other in enumerate(around)
                )
                seams = east[west_of, piece] + east[piece, east_of]
                seams += south[north_of, piece] + south[piece, south_of]
                return seams + repeated - snow[piece]

            old, new = laid[y, x], rng.integers(_NONE, size=len(y))
            worse = np.clip(cost(new) - cost(old), 0, None)
            change = rng.random(len(y)) < np.exp(-worse / heat)
            laid[y[change], x[change]] = new[change]
    return [PIECES[index] for index in laid[down, across]]
