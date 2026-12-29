"""What a receipt line is, in English: "Mjölk Arla 1,5l" is milk, in "dairy & eggs".

Swedish receipts print brand names, sizes and abbreviations. To count, group and question what
was bought ("how many milk did we buy?") each item gets an English name and a label. This is a
dictionary read in code, no model: the same line always gives the same answer, and a word it
does not know is left as printed, labelled "other" (known=False), so a person - or the frontier
model, when they press the button - can fill the gap. Stems are written without accents.
"""

import re
import unicodedata
from dataclasses import dataclass

# label -> its group. The labels are what the person sees; the group is the big heading.
LABELS: dict[str, str] = {
    "meat": "food",
    "fish": "food",
    "dairy & eggs": "food",
    "fruit & veg": "food",
    "grains & bread": "food",
    "pantry": "food",
    "frozen": "food",
    "drinks": "food",
    "snacks & sweets": "food",
    "kitchen & cleaning": "kitchen & home",
    "bathroom & hygiene": "bathroom",
    "other": "other",
}
GROUPS = ["food", "kitchen & home", "bathroom", "other"]

# stem=english, grouped by label. A stem matches a word of the item, or the end of a long
# compound ("kyckling" in "kycklingfile"); the longest stem wins ("kokosmjolk" over "mjolk").
_TABLE = {
    "meat": """kyckling=chicken kott=meat farsa=mince notfars=beef mince blandfars=mixed mince
        flask=pork bacon=bacon korv=sausage falukorv=sausage skinka=ham salami=salami
        biff=beef entrecote=beef lamm=lamb kalkon=turkey revben=ribs hamburgare=burgers
        palagg=cold cuts leverpastej=liver pate kebab=kebab kottbullar=meatballs
        fagel=poultry fransyska=ham schnitzel=schnitzel karre=pork cutlets""",
    "fish": """lax=salmon fisk=fish torsk=cod tonfisk=tuna raka=shrimp rakor=shrimp sill=herring
        makrill=mackerel fiskpinnar=fish fingers kaviar=roe fiskfile=fish fillet abborre=perch
        skaldjur=seafood krabba=crab""",
    "dairy & eggs": """mjolk=milk lattmjolk=milk standardmjolk=milk minimjolk=milk fil=sour milk
        filmjolk=sour milk yoghurt=yogurt jogurt=yogurt gradde=cream smor=butter margarin=margarine
        bregott=butter ost=cheese cheddar=cheese mozzarella=mozzarella fetaost=feta
        kvarg=quark kesella=cottage cheese cremefraiche=creme fraiche agg=eggs
        havredryck=oat drink havremjolk=oat milk sojadryck=soy drink mandeldryck=almond drink
        mellanmjolk=milk laktosfri=lactose free mjolkfri=dairy free
        vispgradde=whipping cream matlagningsgradde=cooking cream halloumi=halloumi
        slices=cheese slices""",
    "fruit & veg": """banan=banana apple=apple paron=pear apelsin=orange citron=lemon lime=lime
        druvor=grapes jordgubbar=strawberries blabar=blueberries hallon=raspberries mango=mango
        avokado=avocado ananas=pineapple melon=melon vattenmelon=watermelon clementin=clementine
        mandarin=mandarin kiwi=kiwi tomat=tomato korsbarstomat=cherry tomatoes gurka=cucumber
        paprika=bell pepper lok=onion rodlok=red onion gullok=onion vitlok=garlic morot=carrot
        morotter=carrots potatis=potato sallad=salad isbergssallad=lettuce spenat=spinach
        broccoli=broccoli blomkal=cauliflower kal=cabbage gronkal=kale vitkal=cabbage
        champinjoner=mushrooms champinjon=mushrooms svamp=mushrooms jordgubb=strawberries
        oliver=olives oliv=olives squash=zucchini aubergine=aubergine majs=corn
        purjolok=leek ingefara=ginger chili=chili persilja=parsley dill=dill koriander=coriander
        basilika=basil rodbeta=beetroot rotfrukter=root vegetables selleri=celery
        ruccola=arugula frukt=fruit gronsaker=vegetables salladslok=spring onion
        sotpotatis=sweet potato plommon=plums persika=peaches nektarin=nectarines
        gronsallad=lettuce babyspenat=spinach bladspenat=spinach rädisor=radishes
        radisor=radishes pumpa=pumpkin fänkal=fennel fankal=fennel kruka=herbs""",
    "grains & bread": """ris=rice basmatiris=rice jasminris=rice pasta=pasta spaghetti=spaghetti
        makaroner=macaroni penne=penne nudlar=noodles mjol=flour vetemjol=wheat flour brod=bread
        bulle=bun bullar=buns knackebrod=crispbread havregryn=oats flingor=cereal musli=muesli
        couscous=couscous bulgur=bulgur tortilla=tortilla pitabrod=pita limpa=bread
        toastbrod=toast frallor=rolls fralla=roll lasagneplattor=lasagne sheets
        quinoa=quinoa polenta=polenta vetekli=wheat bran grahamsmjol=wheat flour
        korn=barley rag=rye raggbrod=rye bread hamburgerbrod=burger buns korvbrod=hot dog buns
        naan=naan baguette=baguette gifflar=pastry kanelbulle=cinnamon bun frukostflingor=cereal
        cornflakes=cornflakes gryn=grains croissant=croissant muffin=muffin donut=donut""",
    "pantry": """olja=oil olivolja=olive oil rapsolja=rapeseed oil socker=sugar salt=salt
        peppar=pepper krydda=spice kryddor=spices ketchup=ketchup senap=mustard majonnas=mayonnaise
        sas=sauce passerade=passata tomatkross=crushed tomatoes tomatpure=tomato puree
        konserv=canned bonor=beans linser=lentils kikartor=chickpeas honung=honey sylt=jam
        nutella=hazelnut spread kokosmjolk=coconut milk buljong=stock vinager=vinegar
        bakpulver=baking powder vaniljsocker=vanilla sugar kakao=cocoa soja=soy sauce pesto=pesto
        curry=curry tahini=tahini jast=yeast pepparkvarn=pepper mill marmelad=marmalade
        ajvar=ajvar tacosas=taco sauce tacokrydda=taco spice tacoskal=taco shells
        majonas=mayonnaise remoulad=remoulade dressing=dressing havssalt=sea salt
        farssas=sauce kryddmix=spice mix gelehallon=jelly sirap=syrup leverpate=pate
        nötsmör=peanut butter notsmor=peanut butter jordnotssmor=peanut butter
        paprikapulver=paprika kanel=cinnamon kardemumma=cardamom lagerblad=bay leaf
        tonfiskburk=canned tuna sardiner=sardines champinjonburk=canned mushrooms
        vitabonor=white beans kidneybonor=kidney beans kokosfett=coconut oil kikart=chickpeas
        bona=beans lins=lentils""",
    "frozen": """fryst=frozen frysta=frozen glass=ice cream pizza=pizza pommes=fries
        djupfryst=frozen""",
    "drinks": """juice=juice vatten=water mineralvatten=mineral water kolsyrat=sparkling water
        lask=soda cola=cola kaffe=coffee te=tea ol=beer vin=wine saft=cordial
        energidryck=energy drink julmust=christmas soda must=soda
        cider=cider whisky=whisky vodka=vodka lightol=light beer folkol=beer bryggkaffe=coffee
        kaffekapslar=coffee capsules chokladdryck=chocolate drink sodavatten=soda water
        apelsinjuice=orange juice smoothie=smoothie""",
    "snacks & sweets": """choklad=chocolate godis=candy chips=chips kex=biscuits notter=nuts
        popcorn=popcorn kaka=cake bakverk=pastry lakrits=liquorice tuggummi=chewing gum
        nyttor=nuts cashew=cashews mandel=almonds russin=raisins marabou=chocolate
        ostbagar=cheese puffs dumle=candy polkagris=candy kladdkaka=cake snacks=snacks
        notblandning=nut mix dadlar=dates frukostbar=snack bar proteinbar=protein bar""",
    "kitchen & cleaning": """diskmedel=dish soap maskindisk=dishwasher tablets diskmaskin=dishwasher
        diskmaskinstabletter=dishwasher tablets tvattmedel=laundry detergent
        skoljmedel=fabric softener skurmedel=scouring cleaner allrengoring=all-purpose cleaner
        hushallspapper=kitchen paper soppasar=bin bags sopsackar=bin bags plastpasar=plastic bags
        aluminiumfolie=foil bakplatspapper=baking paper plastfolie=cling film disksvamp=sponge
        diskborste=dish brush batteri=batteries glodlampa=light bulb tandstickor=matches
        ljus=candles fonstertvatt=window cleaner klorin=bleach wcrent=toilet cleaner
        wc-rent=toilet cleaner toalettrent=toilet cleaner torkpapper=paper towels
        frysspasar=freezer bags matlada=lunch box fotogenpapper=baking paper
        avkalkning=descaler disktrasa=dish cloth stadservett=cleaning wipes spray=cleaning spray
        trasa=cloth fargtvatt=laundry
        tvattpase=laundry pods tvattkapslar=laundry pods fargfangare=colour catcher
        sparkles=cleaner""",
    "bathroom & hygiene": """handtval=hand soap tvalpump=hand soap
        tval=soap schampo=shampoo balsam=conditioner duschtval=shower gel duschgel=shower gel
        tandkram=toothpaste tandborste=toothbrush deodorant=deodorant rakhyvel=razor
        bindor=pads tamponger=tampons toalettpapper=toilet paper vatservetter=wet wipes
        bomullspads=cotton pads blojor=diapers hudkram=lotion kram=cream solskydd=sunscreen
        plaster=plasters munskolj=mouthwash tandtrad=dental floss rakskum=shaving foam
        ansiktskram=face cream tvattlapp=washcloth bomullstops=cotton buds
        fuktkram=moisturiser lipbalm=lip balm nagellack=nail polish cleansing=face cleanser
        sorbet=face cream serum=serum ansiktsmask=face mask""",
}
# Words that are not a product (a deposit, a bag, a discount): never counted.
PREFIX_OK = {"lax", "agg", "ris"}  # short stems that may also start a compound ("laxfile")
NOT_A_PRODUCT = re.compile(r"\b(?:pant|pase|rabatt|retur|bag)\b|kasse\b|kassar\b", re.I)

CHAINS = {
    "willys": "Willys", "willy": "Willys", "ica": "ICA", "coop": "Coop", "hemkop": "Hemköp",
    "lidl": "Lidl", "citygross": "City Gross", "city gross": "City Gross", "tempo": "Tempo",
    "pressbyran": "Pressbyrån", "7-eleven": "7-Eleven", "apotek": "Pharmacy", "kronans": "Kronans",
    "apotea": "Apotea", "systembolaget": "Systembolaget", "ikea": "IKEA", "biltema": "Biltema",
    "clas ohlson": "Clas Ohlson", "h&m": "H&M", "maxi": "ICA", "nara": "ICA",
}  # fmt: skip


def fold(text: str) -> str:
    """Lower case without accents: mjölk and mjolk are the same word."""
    return "".join(
        c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c)
    )


@dataclass(frozen=True)
class Product:
    english: str
    label: str
    known: bool

    @property
    def group(self) -> str:
        return LABELS.get(self.label, "other")


def _build() -> tuple[dict[str, tuple[str, str]], dict[str, tuple[str, str]]]:
    stems: dict[str, tuple[str, str]] = {}
    for label, text in _TABLE.items():
        # "stem=english words" entries; an english value may hold spaces, so split on the
        # next "stem=" rather than on spaces
        for m in re.finditer(r"([^\s=]+)=((?:(?!\s[^\s=]+=).)+)", " ".join(text.split())):
            stems[fold(m[1])] = (m[2].strip(), label)
    by_english = {}
    for english, label in stems.values():
        by_english.setdefault(english, (english, label))
    return stems, {fold(k): v for k, v in by_english.items()}


_STEMS, _ENGLISH = _build()
_LONGEST_FIRST = sorted(_STEMS, key=len, reverse=True)


def _word_match(stem: str, word: str) -> bool:
    if word == stem:
        return True
    if len(stem) <= 3:  # "ost", "agg", "ris", "te": only a whole word or a long compound
        if len(word) < 6:
            return False
        return word.endswith(stem) or (stem in PREFIX_OK and word.startswith(stem))
    return stem in word  # kyckling in kycklingfile


def classify(printed: str) -> Product:
    """The English name and label of a printed receipt line."""
    words = re.findall(r"[a-z0-9\-]+", fold(printed))
    best: tuple[int, str] | None = None
    for stem in _LONGEST_FIRST:
        if any(_word_match(stem, w) for w in words):
            best = (len(stem), stem)
            break
    if best:
        english, label = _STEMS[best[1]]
        return Product(english, label, True)
    for size in (3, 2, 1):  # English typed or read by a frontier model: "laundry detergent"
        for i in range(len(words) - size + 1):
            phrase = " ".join(words[i : i + size])
            if phrase in _ENGLISH:
                english, label = _ENGLISH[phrase]
                return Product(english, label, True)
    cleaned = " ".join(printed.replace("|", " ").split())
    return Product(cleaned.casefold()[:60], "other", False)


def chain(store: str) -> str:
    """The shop as one name: "WILLY:S TUMBA" and "Willys Kungens Kurva" are both Willys."""
    folded = fold(re.sub(r"[:.']", "", store))
    for key, name in CHAINS.items():
        if re.search(rf"\b{re.escape(key)}", folded):
            return name
    return " ".join(store.split()).title()[:40] or "Unknown shop"
