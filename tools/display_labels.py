"""Translate dynamic DeathForth UI values without renaming saved game objects."""
import re

STATUS = 'deathforth/charstats-textfill.df'
ORDERS = 'deathforth/mission-events-human.df'
REPORTS = ('SMASHIN!', 'SHOOTIN!', 'EITHER', 'RUNNIN!', 'FIGHTIN!', 'DEFEND')


def literal(value):
    if any(c in value for c in '"\r\n\0\\'):
        raise ValueError(f'Unsafe display label: {value!r}')
    return ('"' + value + '"').encode('utf8')


def display_edits(original, labels, replacements):
    if ORDERS in original:
        data = original[ORDERS]
        start = data.index(b': combat_report')
        stop = data.index(b': report-orders', start)
        for key in REPORTS:
            token = literal(key)
            if data.count(token, start, stop) != 1:
                raise ValueError(f'Unexpected order report: {key}')
            index = data.index(token, start, stop)
            replacements[ORDERS].append((index, index + len(token), literal(labels[key])))
    if STATUS not in original:
        return
    data = original[STATUS]
    start = data.index(b': blahblah menu_selected_charid')
    # Only display sites call this word. Unknown and custom names pass through.
    names = set(re.findall(rb'(?m)^[ \t]*"([^"\r\n]+)"[ \t]+\$(?:trait|perk)\b',
                           original['deathforth/perkdef.df']))
    for path, source in original.items():
        if path.startswith('deathforth/weapondef'):
            names.update(re.findall(rb'(?m)^[ \t]*custom: ([^\r\n]+)', source))
    lines = [b': ko-status-label']
    for name in sorted(names):
        key = name.strip().decode('utf8')
        if labels.get(key) and labels[key] != key:
            lines.append(b' dup ' + literal(key) + b' $= if drop ' + literal(labels[key]) + b' then;')
    lines.append(b';')
    newline = b'\r\n' if b'\r\n' in data else b'\n'
    replacements[STATUS].append((start, start, newline.join(lines) + newline))
    for field, count in [(b'.trait@', 1), (b'.perk@', 1), (b'weaponid$', 3)]:
        matches = list(re.finditer(re.escape(field) + rb'(?= \+text)', data[start:]))
        if len(matches) != count:
            raise ValueError(f'Unexpected status field count: {field!r}')
        for match in matches:
            offset = start + match.end()
            replacements[STATUS].append((offset, offset, b' ko-status-label'))
