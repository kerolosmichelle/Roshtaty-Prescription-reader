# Matcher results, heldout split

- cases: 20000
- exact row recovered: 12596 (63.0%)
- right product recovered: 15295 (76.5%)
- right brand recovered: 17312 (86.6%)
- precision over lines that got a pick: 76.5%
- lines flagged for review: 11544 (57.7%)
- precision where the matcher did not ask for review: 91.2% on 42.3% of lines

## Confidence bands

| band | cases | share | precision |
| --- | --- | --- | --- |
| high | 9338 | 46.7% | 84.7% |
| medium | 10291 | 51.4% | 70.8% |
| low | 365 | 1.8% | 26.0% |

## Accuracy by kind of damage

| operators on the line | cases | accuracy |
| --- | --- | --- |
| duplicate_char | 3882 | 74.5% |
| swap_adjacent | 3880 | 64.9% |
| pair_swap | 3846 | 68.9% |
| case_mix | 3839 | 80.6% |
| char_to_digit | 3832 | 79.1% |
| dot_noise | 3760 | 80.2% |
| delete_char | 3750 | 69.3% |
| truncate_tail | 3743 | 78.7% |
| split_word | 3659 | 75.6% |
| merge_words | 2103 | 76.6% |
| digit_to_letter | 1849 | 64.0% |
| arabic_variant | 37 | 94.6% |

| edits | cases | accuracy |
| --- | --- | --- |
| 2 | 7718 | 74.9% |
| 1 | 7573 | 82.2% |
| 3 | 3665 | 71.1% |
| 4 | 1044 | 65.5% |

## Failures

| kind | cases |
| --- | --- |
| wrong_drug | 1499 |
| wrong_strength | 1315 |
| near_miss_brand | 1183 |
| wrong_form | 702 |
| no_candidate | 6 |

## Worst failure cases

| band | confidence | line | expected | got |
| --- | --- | --- | --- | --- |
| high | 1.0 | `ibuprofen-.db k pharma 400m gg tabs 1/2` | Ibuprofen- D B K Pharma 400mg | Alphafen |
| high | 1.0 | `gluco lipptin m xr 5 mg/100 mg 1x2` | Glucoliptin M XR 5 mg/1000 mg | Glucovance 1000/5mg |
| high | 1.0 | `PYRA,ACTITAS TAB. 500MG` | Pyral Actifast | Pyral |
| high | 1.0 | `CEFTRIAXONE 1000 M6 X2` | CEFTRIAXONE 1000 mg | Cefaxone |
| high | 1.0 | `Liptitam.Igmm Tabs` | Liptitam 1 gm | Liptitam Xr |
| high | 1.0 | `fucdiicacid –pan ax pharma crm 1-0-1 i` | Fucidic acid –panax pharma | Pharma-Flam |
| high | 1.0 | `LEvOFlOXACiN-ocT oBEeR pharmA 75O mg` | Levofloxacin-October Pharma 750 mg | Alfacef |
| high | 1.0 | `LInaDiaBEt Com b2.5/85O mg tab` | Linadiabet comb 2.5/850 mg | Linadiabet 5 mg |
| high | 1.0 | `ALEX C0D TAB` | Alexcorda | Alexodiab |
| high | 1.0 | `vonopr aivri 20mg.tab` | Vonopravin 20mg | Vonopramer 20mg |
| high | 1.0 | `Fuoosemi De-Alex, Tab 4Omg 2 X 2` | Furosemide-Alex | Alexodiab |
| high | 1.0 | `OTRIVIN ADUITSPR4Y DROPS 1X3` | OTRIVIN adult spray | Otrivin |
| high | 1.0 | `Ondansetron–E1 Nlle Syr` | Ondansetron –El Nile | Idivomtron |
| high | 1.0 | `KETO 6ESC SR 200rng caps 2x1` | KETOGESIC SR 200mg | Ketolgin ® SR |
| high | 1.0 | `FLUB RRORIK EFF TAB 1-0-1` | Flubronk ® | FLUB |
| high | 1.0 | `PARA CALET 30,TABS 2 X 2` | Paracalcet 30mg | Paramol |
| high | 1.0 | `Xithr ommin 500m 1/2 S` | Xithromin 500 mg | Xithrone |
| high | 1.0 | `AZATHIOPRINE MYLA TABS` | AZATHIOPRINE Mylan | AZATHIOPRINE |
| high | 1.0 | `Oxaliplatin Aqvida 5Omg /10 M X2` | Oxaliplatin Aqvida 50 mg /10 ml | oxaliplatin |
| high | 1.0 | `PANTO PRARN 40 MG 2 X 2` | Pantopram 40 mg | PANTOPI 40 mg |
| high | 1.0 | `SWIXO IN. drops` | SWIXOLINE | SWIXOLATE |
| high | 1.0 | `KA PECT .CCOMPOUD SUSP. 1X2 ..` | KAPECT COMPOUND | Kapect |
| high | 1.0 | `xanaxx 0.5 m6 tabs f2` | XANAX 0.5 mg | Xanax Xr |
| high | 1.0 | `SalBoven .Forte tab.` | Salbovent Forte | Salbovent |
| high | 1.0 | `ADV0 CHL 5 TAB` | Advochol 5 mg | Advoxin |
