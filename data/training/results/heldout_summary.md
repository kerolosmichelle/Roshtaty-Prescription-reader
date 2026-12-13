# Matcher results, heldout split

- cases: 20000
- exact row recovered: 11345 (56.7%)
- right product recovered: 15313 (76.6%)
- right brand recovered: 17304 (86.5%)
- precision over lines that got a pick: 76.6%
- lines flagged for review: 11544 (57.7%)
- precision where the matcher did not ask for review: 91.3% on 42.3% of lines

## Confidence bands

| band | cases | share | precision |
| --- | --- | --- | --- |
| high | 9340 | 46.7% | 84.8% |
| medium | 10282 | 51.4% | 71.0% |
| low | 372 | 1.9% | 26.9% |

## Accuracy by kind of damage

| operators on the line | cases | accuracy |
| --- | --- | --- |
| duplicate_char | 3882 | 74.6% |
| swap_adjacent | 3880 | 65.0% |
| pair_swap | 3846 | 69.0% |
| case_mix | 3839 | 80.7% |
| char_to_digit | 3832 | 79.2% |
| dot_noise | 3760 | 80.2% |
| delete_char | 3750 | 69.4% |
| truncate_tail | 3743 | 78.8% |
| split_word | 3659 | 75.5% |
| merge_words | 2103 | 76.6% |
| digit_to_letter | 1849 | 65.1% |
| arabic_variant | 37 | 89.2% |

| edits | cases | accuracy |
| --- | --- | --- |
| 2 | 7718 | 75.0% |
| 1 | 7573 | 82.2% |
| 3 | 3665 | 71.2% |
| 4 | 1044 | 65.8% |

## Failures

| kind | cases |
| --- | --- |
| wrong_drug | 1502 |
| wrong_strength | 1289 |
| near_miss_brand | 1188 |
| wrong_form | 702 |
| no_candidate | 6 |

## Worst failure cases

| band | confidence | line | expected | got |
| --- | --- | --- | --- | --- |
| high | 1.0 | `ibuprofen-.db k pharma 400m gg tabs 20` | Ibuprofen- D B K Pharma 400mg | Alphafen |
| high | 1.0 | `GLUCO LIPPTIN M XR 5 MG/100 MG 1X2` | Glucoliptin M XR 5 mg/1000 mg | Glucovance 1000/5mg |
| high | 1.0 | `PYRA,ACTITAS TAB. 500MG Z A4 S` | Pyral Actifast | Pyral |
| high | 1.0 | `CEFTRIAXONE 1000 M6 X2` | CEFTRIAXONE 1000 mg | Cefaxone |
| high | 1.0 | `LIPTITAM.IGMM TABS` | Liptitam 1 gm | Liptitam Xr |
| high | 1.0 | `Fucdiicacid –Pan Ax Pharma Crm 1-0-1 24` | Fucidic acid –panax pharma | Pharma-Flam |
| high | 1.0 | `levofloxacin-oct obeer pharma 75o mg` | Levofloxacin-October Pharma 750 mg | Alfacef |
| high | 1.0 | `LInaDiaBEt Com b2.5/85O mg tab` | Linadiabet comb 2.5/850 mg | Linadiabet 5 mg |
| high | 1.0 | `alex c0d tab t2` | Alexcorda | Alexodiab |
| high | 1.0 | `Vonopr Aivri 20Mg.Tab 30 T2` | Vonopravin 20mg | Vonopramer 20mg |
| high | 1.0 | `FUOOSEMI DE-ALEX, TAB 4OMG 2 X 2` | Furosemide-Alex | Alexodiab |
| high | 1.0 | `Otrivin Aduitspr4Y 1/2` | OTRIVIN adult spray | Otrivin |
| high | 1.0 | `ONDANSETRON–E1 NLLE SYR 30` | Ondansetron –El Nile | Idivomtron |
| high | 1.0 | `Keto 6Esc Sr 200Rng Caps 2X1` | KETOGESIC SR 200mg | Ketolgin ® SR |
| high | 1.0 | `Flub rrorik eff tab 1-0-1` | Flubronk ® | FLUB |
| high | 1.0 | `Para Calet 30,Tabs 2 X 2` | Paracalcet 30mg | Paramol |
| high | 1.0 | `XITHR OMMIN 500M 1/2 24` | Xithromin 500 mg | Xithrone |
| high | 1.0 | `AZATHIOPRINE MYLA TABS` | AZATHIOPRINE Mylan | AZATHIOPRINE |
| high | 1.0 | `OXALIPLATIN AQVIDA 5OMG /10 M X2` | Oxaliplatin Aqvida 50 mg /10 ml | oxaliplatin |
| high | 1.0 | `PANTO PRARN 40 MG 2 X 2 S.A` | Pantopram 40 mg | PANTOPI 40 mg |
| high | 1.0 | `SWIXO IN. drops` | SWIXOLINE | SWIXOLATE |
| high | 1.0 | `KA PECT .CCOMPOUD SUSP. 1X2 21` | KAPECT COMPOUND | Kapect |
| high | 1.0 | `XANAXX 0.5 M6 TABS 21` | XANAX 0.5 mg | Xanax Xr |
| high | 1.0 | `SalBoven .Forte tab.` | Salbovent Forte | Salbovent |
| high | 1.0 | `ADV0 CHL 5 TAB S` | Advochol 5 mg | Advoxin |
