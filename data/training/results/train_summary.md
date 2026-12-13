# Matcher results, train split

- cases: 10000
- exact row recovered: 5695 (57.0%)
- right product recovered: 7645 (76.4%)
- right brand recovered: 8655 (86.6%)
- precision over lines that got a pick: 76.4%
- lines flagged for review: 5664 (56.6%)
- precision where the matcher did not ask for review: 91.6% on 43.4% of lines

## Confidence bands

| band | cases | share | precision |
| --- | --- | --- | --- |
| high | 4781 | 47.8% | 85.4% |
| medium | 5021 | 50.2% | 69.3% |
| low | 198 | 2.0% | 39.9% |

## Accuracy by kind of damage

| operators on the line | cases | accuracy |
| --- | --- | --- |
| delete_char | 1964 | 68.4% |
| pair_swap | 1946 | 69.0% |
| case_mix | 1929 | 79.0% |
| duplicate_char | 1894 | 74.5% |
| char_to_digit | 1893 | 80.5% |
| split_word | 1883 | 75.6% |
| dot_noise | 1859 | 79.7% |
| swap_adjacent | 1844 | 66.3% |
| truncate_tail | 1800 | 78.4% |
| merge_words | 1124 | 75.0% |
| digit_to_letter | 911 | 63.0% |
| arabic_variant | 25 | 84.0% |

| edits | cases | accuracy |
| --- | --- | --- |
| 2 | 3916 | 75.8% |
| 1 | 3770 | 82.2% |
| 3 | 1786 | 68.5% |
| 4 | 528 | 67.0% |

## Failures

| kind | cases |
| --- | --- |
| wrong_drug | 746 |
| wrong_strength | 632 |
| near_miss_brand | 599 |
| wrong_form | 378 |

## Worst failure cases

| band | confidence | line | expected | got |
| --- | --- | --- | --- | --- |
| high | 1.0 | `ibupr0f` | Ibuprofen | Alphafen |
| high | 1.0 | `derm ovaate, ointment` | DERMOVATE | DERMACURE |
| high | 1.0 | `abirateron sandz® 50o mg,tabs 1-0-1` | Abirateron Sandoz® 500 mg | Abiraterone-EVA Pharma |
| high | 1.0 | `VETO CE7AMOOL, TABS` | VETOCETAMOL | Vetoyagra 50 mg |
| high | 1.0 | `ISOFLUR ANE-5EDIC INHALER 24` | Isoflurane-Sedico | Isoflurane |
| high | 1.0 | `erasta pxe eo 5/40 mg tab. x2` | Erastapex Co 5/40 mg | ERASTAPEX 40mg |
| high | 1.0 | `FUSI.IDI ACID GEL 2 X 2` | Fusidic acid | Fusiderm |
| high | 1.0 | `lact ulos .hheksyp` | Lactulose Hek | Duphalac |
| high | 1.0 | `PREDNI SOLONE SMG TAB TAB 20` | PREDNISOLONE 5mg tab. | Disprelone-D |
| high | 1.0 | `PY RAL ACFIFAS.` | Pyral Actifast | Pyral |
| high | 1.0 | `Medo Pr Tabs 2 X 2` | Meclopram | medoxdipin |
| high | 1.0 | `PROGESTERONE KAHIRRA 5O MG/M INJ 1 X 2` | Progesterone Kahira 50 mg/ml | Progesterone -AIT 50 mg |
| high | 1.0 | `ONDANSETRON –EI NILE SYP` | Ondansetron –El Nile | Idivomtron |
| high | 1.0 | `DO LPHIN K 7S CAPS 1-0-1` | Dolphin k 75 SR | Dolphin K |
| high | 1.0 | `LOSARF A. TABS 50MG X2` | Losartan | Losar |
| high | 1.0 | `an7 acid-jedco, tab` | ANTACID-JEDCO | JEDCOFLACIN |
| high | 1.0 | `linadiabet cob 2.5/500 mm tab. x2` | Linadiabet comb 2.5/500 mg | Linadiabet 5 mg |
| high | 1.0 | `magn abio1c inj s` | MAGNABIOTIC | Magnevist |
| high | 1.0 | `LEVOF L0 TAB 250MG` | Levoflox | LEE-FLOX 250mg |
| high | 1.0 | `Capo Tir 50 Mg Tab` | CAPOTRIL 50 mg | Capoten 50 mg |
| high | 1.0 | `CEFTRIAXONE -EV4PHARRNA 1GM 1*2 10` | Ceftriaxone - Evapharma 1gm | Ceftriaxone –API 1 gm |
| high | 1.0 | `SPIRON OLACTTNE (DELTA) TAB 2 X 2` | Spironolactone (Delta) | Deltaclav |
| high | 1.0 | `Praziquantel Attabs` | PRAZIQUANTEL AIT | Praziquantel |
| high | 1.0 | `CLARITHROMYCIN - EVA PHARRNMTAB` | Clarithromycin - EVA Pharma | Alphaclarin |
| high | 1.0 | `PARACETAMOL –AMAN PHHAR M4 I` | Paracetamol –Aman pharma | Paracetamol |
