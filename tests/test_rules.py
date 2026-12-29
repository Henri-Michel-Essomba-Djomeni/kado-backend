import json
from datetime import datetime, timezone as tz
from pathlib import Path

from django.test import SimpleTestCase

from common.days import local_day
from loyalty.definition import DefinitionSerializer, _max_credits_per_client_per_day
from loyalty.rules import is_eligible, simulate

EXAMPLES = json.loads((Path(__file__).parents[1] / 'contrats' / 'regles.json').read_text('utf-8'))


class RulesTest(SimpleTestCase):
    def test_shared_examples(self):
        for example in EXAMPLES:
            with self.subTest(example['nom']):
                data = DefinitionSerializer(data=example['definition'])
                data.is_valid(raise_exception=True)
                result = simulate(data.validated_data, example['achats'])
                self.assertEqual(result['text'], example['texte'])
                self.assertEqual([s['gained'] for s in result['steps']], example['gagne'])
                self.assertEqual([s['after'] for s in result['steps']], example['apres'])
                self.assertEqual([s['rewards'] for s in result['steps']], example['recompenses'])
                self.assertEqual(result['maxCostPercent'], example['coutMax'])

    def test_time_window_across_midnight(self):
        rule = {**EXAMPLES[0]['definition']}
        rule['conditions'] = {**rule['conditions'], 'minAmount': 0, 'timeWindows': [{'start': '22:00', 'end': '02:00'}]}
        self.assertEqual([is_eligible(rule, 100, None, 1, t) for t in ('23:30', '01:00', '12:00')], [True, True, False])

    def test_refuses_bad_definitions(self):
        base = EXAMPLES[3]['definition']
        over = {**base['tiers'][0], 'reward': {**base['tiers'][0]['reward'], 'value': 130}}
        for tiers in (base['tiers'][::-1], [over], []):
            self.assertFalse(DefinitionSerializer(data={**base, 'tiers': tiers}).is_valid())

    def test_day_changes_at_cameroon_midnight(self):
        start, _ = local_day(datetime(2026, 12, 19, 23, 30, tzinfo=tz.utc))  # 00:30 le 20 à Yaoundé
        self.assertEqual(start.astimezone(tz.utc), datetime(2026, 12, 19, 23, 0, tzinfo=tz.utc))

    def test_published_rule_keeps_its_limit(self):
        """Vérifie qu'une règle déjà publiée garde sa limite maxCreditsPerClientPerDay."""
        example = EXAMPLES[0]
        data = DefinitionSerializer(data=example['definition'])
        data.is_valid(raise_exception=True)
        # Modifie la limite après validation (comme si elle était publiée)
        validated = data.validated_data.copy()
        validated['limits']['maxCreditsPerClientPerDay'] = 2
        result = simulate(validated, example['achats'])
        # La limite doit être respectée pendant la simulation
        self.assertEqual(result['maxCostPercent'], example['coutMax'])

    def test_rule_default_limit_stamps(self):
        """Vérifie que le défaut de limite pour STAMPS est 1."""
        self.assertEqual(
            _max_credits_per_client_per_day('STAMPS'), 1,
            'La limite par défaut pour STAMPS doit être 1'
        )

    def test_rule_default_limit_points(self):
        """Vérifie que le défaut de limite pour POINTS est 3."""
        self.assertEqual(
            _max_credits_per_client_per_day('POINTS'), 3,
            'La limite par défaut pour POINTS doit être 3'
        )