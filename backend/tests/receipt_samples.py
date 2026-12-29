"""Text of real receipts, as Tesseract read the photos on the Pi and as pdftotext read the PDF.
Kept as they came, noise included: the reader has to cope with it."""

# A Willys receipt photographed with a thumb on it and a big logo; the bold total is misread.
WILLYS_PHOTO = """N N SS  : XS  SS
AAS EEN ORS Se Ey SS S

Bi ai. lll                          .  SO
JiLLY:5 |
4                      Strasse Å
ar affärsidé: Sveriges billigaste matkasse Nn
SÖN
WILLY:S TUMBA                RS \\
TEL: 08-53067650             ee
Org: 566163-2232            EX
ala ltrtrt
HALKIDIKI OLIVER UK               28,90    AS
MAJS 3P                          22,90     |

SUPER CRUNCH 750G                  24,90
ORIGINALROST 1KG                 26,90    3
GREEK PITA 5P                     23,90    :
SOFT BUN SESAM 300G                28,29    SO
LAXFILÉ 4X125G                   93,90     N
KÖTTBULLAR KYCKLING                48,90     N
SOJA JAPANSK 160ML                21,50    \\
SALT M JOD 6006                   13,90    i
GURKA IMPORT        35t*14,90     44,70    NS
3 * Rabatt:GURKA                -15,00    ÅN
APELSINJUICE 1L                  23,90

BURGER SLICES CHILI                22,90     |
declan we Habits Arr Bite cee Wacken Unk Tee P    SÅ
Totalt 15 varor                        h
Totalt        | 0,49  SEK    N
~rimen på allt a@llacg nae    |
"""

# A long, creased produce receipt on a wooden table: prices far from names, struck-out old prices.
LONG_PHOTO = """= Paratha                                      32.99 ss
= KYCKLINGBEN                              43:06
pa    "KAMPANJ"                                 39.95 =
= KYCKLINGFILE                              84.05 ©
=    KAMPANJ”                                 64.95  4
= HEL KYCKLING                              82.04 -
= 1.660 x 36.95 KR / KG                         61.33 &
5 KAMPANJ”                                          E
=  BASMATI RIS                                20-06 ©
= "KAMPANJ"                                  19.95 =
I RÄDISOR KNIPPA                           25:00 =
= 2x12.95                                     19.95 ©
"KAMPANJ"                                          =
= SPENAT                                      39.90 =
= 2x 19.05                                               |
I PAPRIKA GRÖN                7.98 =
I 0.445 x 17.95 KR/KG                                     =
3 PLASTKASSE                                  6.00 =
I 3x 2,00                                                    re
4 MINI GURKA                                  40.66 =
3 0.740 x 54.95 KR/ KG                                    =
i GURKA                                        24-00 =
= 2x 10.05                                      16.95 =
= "KAMPANJ?                                           Så
+ POTATIS LÖSVIKT                            42.10 =
= 2035 x 5.95 KR/KG                                         =
I GUAVA                                          58.01 =
" 0,655 x 89.95 KR/ KG                                         =
3    KVISTTOMATER                               24.63
+ 0.705 x 34.95 KR/KG                                  =
= RÖDA PLOMMON                              28.36 B=
3 0.710 x 39.95 KR/KG                                         =
AVOCADO I NAT                                19.95 ~
= BANANER                                       14.88, =
}     0.998 x 12.95 KR/ KG
:    APELSINER                                     29.22      =
I (1,486 x 19.95 KR / KG                                        3
| ÄPPLEN ROYAL GALA                       19.43 >
= 1.300 x 14.95 KR/KG                                      ==
| GRANATAPPLE                                 17.00 ee
3 0.688 x 24.85 KR I KG                                           a
=  Totalt före Rabatt                               645.62      x
1   Totalt Rabatt                                    -72.48      =
REDISOR | KNIPPA 2 FOR19-0&       a         -5,95
BURKAZFOR 16,95                         ~4,95
ber produkter         SEK)                  25
otalt att betala      )
tala (2 Nao — 873,14
"""

# The ICA e-receipt PDF (its text layer), both pages.
ICA_PDF = """Kvittokopia - gäller ej för retur
ICA Supermarket Salem
Säby Torg 27
14430 Rönninge
Säby Torg 27
144 30 Rönninge
Tel.nr. 08-53474060
Org.nr. 556606-0280
Instagram: icasalem
www.ica.se/salem
Datum
Tid
Org nr
Kvitto nr
Kassa
Kassör
2026-12-22
16:14
SE556606028001
6553
03
77076
Beskrivning Artikelnummer Pris Mängd Summa(SEK)
Champinjon ask 2041870 16,85 1,00 st 16,85
Dill Flowpack 2139987 15,01 1,00 st 15,01
Fish & crisp 2130356 55,95 1,00 st 55,95
Frukostägg Frigå L 1203220 37,43 1,00 st 37,43
ICA Pappkasse 30L 2145801 4,00 1,00 st 4,00
*Laxfilé 2387227 129,00 1,32 kg 275,19
Laxsida 129kr/kg -104,65
*Lion White 2-pack 2159602 10,00 1,00 st 14,95
Lion 2-pack 10kr/st -4,95
Majs förkokt vac 2096331 23,65 1,00 st 23,65
Originalrost 1024065 33,06 1,00 st 33,06
Standmjölk 3% ESL 1520783 17,60 1,00 st 17,60
White Sweet Fruit 2024084 19,82 1,00 st 19,82
Ätmogen Avokado 3 2142371 39,95 1,00 st 39,95
Betalat 443,86
Moms % Moms Netto Brutto
6,00 24,90 414,96 439,86
25,00 0,80 3,20 4,00
Erhållen rabatt -109,60
Avrundning 0,00
Lojalitetspoäng 50,00
Kort 393,86
Betalningsinformation
Term:1710005691 SWE:2710010
Mastercard ************0856
Butik:13747
2026-12-22 16:14 AID:A0000000041010
TVR:000004800A TSI:0000
Ref:000569138693 222 Rsp:00 R92981 K/1 7
Contactless
Köp 393,86
Varav moms 22,80
Totalt SEK 393,86
Spara kvittot
Öppettider:
Mån-Fre: 07.00-21.00
Lör-Sön: 08.00-21.00
Avvikande öppettider kan förekomma vid
helgdagar.
Alla returer hanteras i förbutiken.
TACK FÖR BESÖKET!
VÄLKOMMEN ÅTER
4401374703001346771222268
"""
