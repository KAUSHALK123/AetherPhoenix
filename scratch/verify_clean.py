import re

forbidden = [
    '1.30', '1.88', '0.44', '1.44', '1.10', '0.51', '4.58',
    '75/75', 'Invalid Action', 'State Inconsistency', 'dag.replanned'
]

for fname in ['main.tex', 'main_highlighted.tex']:
    with open(fname, 'r', encoding='utf-8') as f:
        content = f.read()
    for word in forbidden:
        if word in content:
            print(f'WARNING: Found "{word}" in {fname}!')

# Also check that all required new terms are present:
required = [
    'Permission/Policy Violation',
    'Unmapped/Unknown Exception',
    '50/75', '66.7%',
    '50/50', '100.0%',
    '50/125', '40.0%',
    '100/125', '80.0%',
    '2.05', '2.06', '2.30', '0.001',
    'AMD Ryzen 7 8845HS', '15.26', 'Windows 11', 'Python 3.14.4'
]

for fname in ['main.tex', 'main_highlighted.tex']:
    with open(fname, 'r', encoding='utf-8') as f:
        content = f.read()
    for word in required:
        if word not in content:
            print(f'ERROR: Missing required term "{word}" in {fname}!')

print('Verification script finished.')
