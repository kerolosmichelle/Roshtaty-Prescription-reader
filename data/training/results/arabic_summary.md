# Matcher results, arabic split

- cases: 5000
- exact row recovered: 4163 (83.3%)
- right product recovered: 4758 (95.2%)
- right brand recovered: 4883 (97.7%)
- precision over lines that got a pick: 95.2%
- lines flagged for review: 196 (3.9%)
- precision where the matcher did not ask for review: 98.2% on 96.1% of lines

## Confidence bands

| band | cases | share | precision |
| --- | --- | --- | --- |
| high | 4863 | 97.3% | 97.8% |
| medium | 137 | 2.7% | 2.9% |
| low | 0 | 0.0% | 0.0% |

## Accuracy by kind of damage

| operators on the line | cases | accuracy |
| --- | --- | --- |
| arabic_variant | 987 | 95.2% |

| edits | cases | accuracy |
| --- | --- | --- |
| 0 | 4020 | 95.2% |
| 1 | 973 | 95.2% |
| 2 | 7 | 100.0% |

## Failures

| kind | cases |
| --- | --- |
| wrong_strength | 114 |
| near_miss_brand | 112 |
| wrong_form | 11 |
| wrong_drug | 5 |

## Worst failure cases

| band | confidence | line | expected | got |
| --- | --- | --- | --- | --- |
| high | 1.0 | `اسبو أقراص ٣٠٠ مجم` | Aspo Nasr | Aspocid |
| high | 1.0 | `اسبوسيد أقراص ٧٥ مجم كل ٦ ساعات` | Aspocid Paediatric | Aspocid |
| high | 1.0 | `اموكسيل معلق كل ١٢ ساعة لمدة شهر` | Amoxil Fort | Amoxil |
| high | 1.0 | `اموكسيسيللين كبسولة لمدة ١٠ أيام` | Amoxycillin | Amoxicillin |
| high | 1.0 | `اموكسيسيللين ٥٠٠ مجم كل ٦ ساعات قبل الأكل` | Amoxycillin | Amoxicillin |
| high | 1.0 | `اموكسيسيللين كبسولات ٤ مرات يوميا` | Amoxycillin | Amoxicillin |
| high | 1.0 | `ا-موكس فيال ٥٠٠ مجم لمدة ٧ أيام` | E-Mox | Moxynil |
| high | 1.0 | `اوجمينتين معلق ٤ مرات يوميا لمدة شهر` | Augmentin Duo | Augmentin |
| high | 1.0 | `اوجمينتين معلق كل ١٢ ساعة` | Augmentin Es-600 Pd. For Oral Susp. | Augmentin |
| high | 1.0 | `اباساجلار كل ٨ ساعات لمدة أسبوع قبل الأكل` | Abasaglar Kwikpen | Abasaglar |
| high | 1.0 | `فوروسيميدي-اليكس أمبولة ٤٠ مجم كل ٨ ساعات` | Furosemide-Alex | Furosemide |
| high | 1.0 | `بريدنيسولوني-افا أقراص ٥ مجم` | Prednisolone-Eva | Prednisolone |
| high | 1.0 | `اونيبريدول شراب كل ٨ ساعات لمدة ٥ أيام` | Unipridol Forte | Unipridol |
| high | 1.0 | `اوتريفين نقط ٠.١ % مرة يوميا` | Otrivin Menthol | Otrivin |
| high | 1.0 | `اسبيرين أقراص ٤ مرات يوميا` | Aspirin Protect | Aspirin-Chemipharm |
| high | 1.0 | `اسبو قرص كل ٨ ساعات لمدة أسبوع قبل الأكل` | Aspo Nasr | Aspocid |
| high | 1.0 | `اسبوسيد أقراص ٧٥ مجم لمدة شهر` | Aspocid Paediatric | Aspocid |
| high | 1.0 | `اموكسيسيللين كبسولة ٥٠٠ مجم كل ١٢ ساعة لمدة أسبوعين` | Amoxycillin | Amoxicillin |
| high | 1.0 | `اموكسيسيللين ٥٠٠ مجم ٣ مرات يوميا` | Amoxycillin | Amoxicillin |
| high | 1.0 | `ا-موكس فيال ٢٥٠ مجم كل ٦ ساعات` | E-Mox | Moxynil |
| high | 1.0 | `اوجمينتين معلق` | Augmentin Es-600 Pd. For Oral Susp. | Augmentin |
| high | 1.0 | `باراسيتامول أقراص ٥٠٠ مجم ٤ مرات يوميا` | Paracetamol | Paracetamol-Cid |
| high | 1.0 | `بيرال قرص ٥٠٠ مجم ٤ مرات يوميا` | Pyral Actifast | Pyral |
| high | 1.0 | `بروفينال لمدة ٥ أيام` | Profinal Paediatric | Profinal |
| high | 1.0 | `فولتارين قرص ٤ مرات يوميا لمدة ٧ أيام` | Voltaren Sr | Voltaren |
