from scoutlab import data

ms = data.matches(1267, 107)
for m in ms:
    h = m['home_team']['home_team_name']
    a = m['away_team']['away_team_name']
    if 'Congo' in h or 'Congo' in a:
        print(m['match_id'], m['match_date'], h, 'v', a)
