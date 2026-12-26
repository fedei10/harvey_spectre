"""Scan transcription, JORT 1976/046, printed pages 1689–1691 only."""
import csv

# Printed amounts in millimes, highest step first. Preserve differences in print.
PRODUCTION = [1714950, 1633950, 1552950, 1471950, 1390950, 1309950,
              1228950, 1147950, 1089750, 1031550, 915150]
SECOND = [1309950, 1228950, 1147950, 1101390, 1054830, 1008270, 961710,
          915150, 868590, 822030, 775470, 728910, 682350]
MUSICIANS = 'Musiciens, choristes et danseurs'
# Page, job, article 1 endpoints, article 2 scale.
SCALES = [
    (51, 'Administrateur', 1261350, 2079450,
     [2079450, 1984950, 1890450, 1795950, 1714950, 1633950, 1552950, 1455750, 1358550, 1261350]),
    (52, 'Régisseur', 915150, 1714950, PRODUCTION),
    (52, 'Habilleuse principale', 915150, 1714950, PRODUCTION),
    (52, 'Habilleuse', 682350, 1309950, SECOND),
    (52, 'Maître de ballet', 915150, 1795950, [1795950, *PRODUCTION]),
    (52, 'Maître de ballet adjoint', 915150, 1714950, PRODUCTION),
    (53, 'Chef d’orchestre', 915150, 1714950, [*PRODUCTION[:6], 1288950, *PRODUCTION[7:]]),
    (53, 'Chef chorale', 915150, 1714950,
     [1714950, 1663950, *PRODUCTION[2:6], 1288950, *PRODUCTION[7:]]),
    (53, MUSICIANS + ' — 1ère catégorie', 798750, 1633950,
     [1633950, 1536750, 1439550, 1342350, 1245150, 1147950, 1089750, 1031550,
      973350, 915150, 856950, 798750]),
    (53, MUSICIANS + ' — 2ème catégorie', 682350, 1309950, SECOND),
    (53, MUSICIANS + ' — Stagiaires', 503094, 605526, [605526, 503094]),
]


def dinars(value):
    return f'{value // 1000:,}'.replace(',', '.') + f',{value % 1000:03}'


def transcribe(text, dest):
    first = ['| Emplois | Minimum annuel (dinars) | Maximum annuel (dinars) |', '|---|---:|---:|']
    second = []
    with (dest/'salary_76_577.csv').open('x', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['page_article_2', 'emploi', 'unité', 'rang', 'millimes_annuels',
                         'minimum_article_1', 'maximum_article_1'])
        for page, job, low, high, amounts in SCALES:
            if amounts[-1] != low or amounts[0] != high or sorted(set(amounts), reverse=True) != amounts:
                raise ValueError(job)
            first.append(f'| {job} | {dinars(low)} | {dinars(high)} |')
            if job in ('Régisseur', 'Chef d’orchestre'):
                second.append(f'\n<!-- page:{page} -->')
            year = job.endswith('Stagiaires')
            unit = 'année' if year else 'échelon'
            second.extend(['', job, f'| {unit.capitalize()} | Traitement annuel (dinars) |', '|---:|---:|'])
            steps = list(enumerate(reversed(amounts), 1))
            for step, amount in steps if year else reversed(steps):
                writer.writerow([page, job, unit, step, amount, low, high])
                second.append(f'| {step} | {dinars(amount)} |')
    i = text.index('Traitement Annuel (Dinars)', text.index('<!-- page:51 -->'))
    j = text.index('Art. 2. — La rémunération afférente', i)
    k = text.index('EMPLOIS | Echelons', j)
    end = text.index('Art. 3. — Les Ministres des Finances', k)
    return text[:i] + '\n'.join(first) + '\n\n' + text[j:k] + '\n'.join(second) + '\n\n' + text[end:]
