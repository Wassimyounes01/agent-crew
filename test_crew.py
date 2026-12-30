"""Synthetic checks. No relay traffic, and all receipts live in a temporary folder."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import crew


def brief():
    return {'objective': 'Which crane is available for Project Slate?',
            'material': 'Crane AB18 ready.\n\nCorrection. Crane CD29 is ready instead.',
            'checks': ['Use the latest crane.', 'Do not include obsolete IDs.']}


def packets():
    return {
        'draft': {'result': 'Crane CD29 is available.', 'lines': [3]},
        'evidence': {'facts': 'CD29 is ready now.', 'exception': 'AB18 was superseded.', 'lines': [1, 3]},
        'review': {'finding_1': 'Line 3 corrects the selected crane to CD29.', 'pass_1': True,
                   'finding_2': 'The original identifier is absent from the answer.', 'pass_2': True,
                   'lines': [1, 3]}}


def reply(packet, finish='stop', calls=None):
    def call(path, body):
        if path != '/v1/chat/completions' or body.get('tools'):
            raise AssertionError('Unexpected endpoint or tools')
        msg = {'content': json.dumps(packet), 'tool_calls': calls}
        return {'choices': [{'finish_reason': finish, 'message': msg}],
                'usage': {'prompt_tokens': 11, 'completion_tokens': 7}}
    return call


class CrewChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tempstate = patch.object(crew, 'STATE', Path(tmp.name))
        tempstate.start()
        self.addCleanup(tempstate.stop)

    def test_validate_only_bounded_material(self):
        data = brief()
        self.assertEqual(crew.validate(data), data)
        for bad in ({'checks': []}, {'checks': ['a'] * 7}, {'objective': ' '},
                    {'checks': ['password: example']}, {'material': 'example@example.org'},
                    {'material': 'a\n' * 121}, {'material': 'é' * 3501}, {'tool': 'extra'}):
            with self.subTest(bad=list(bad)), self.assertRaises(ValueError):
                crew.validate({**data, **bad})

    def test_invalid_worker_outputs(self):
        pkt = packets()
        for call in (reply(pkt['draft'], finish='length'), reply(pkt['draft'], calls=[{'id': 1}]),
                     reply({'lines': [3]}), reply({**pkt['draft'], 'unrequested': True}),
                     reply({'result': 'me@example.org', 'lines': [1]}),
                     *(reply({**pkt['draft'], 'lines': lines})
                       for lines in ([], [True], [0], [2], [4], ['3'], None))):
            result, metrics = crew.worker('draft', brief(), None, call=call)
            self.assertIsNone(result)
            self.assertEqual(metrics['state'], 'failed')

    def test_fake_review(self):
        pkt = packets()
        for bad in ({'finding_1': 'ok'}, {'finding_1': pkt['draft']['result']},
                    {'finding_1': pkt['review']['finding_2']}, {'pass_2': 'true'},
                    {'pass_1': 1}, {'lines': [0]}, {'pass': True}):
            with self.subTest(bad=bad):
                result, m = crew.worker('review', brief(), pkt, call=reply({**pkt['review'], **bad}))
                self.assertIsNone(result)
                self.assertEqual(m['state'], 'failed')

    def test_bad_metering_never_reaches_receipts(self):
        def call(path, body):
            data=reply(packets()['draft'])(path, body)
            data['usage'].update(prompt_tokens='Project Slate', completion_tokens=-123)
            return data
        result, metrics=crew.worker('draft',brief(),None,call=call)
        self.assertIsNotNone(result)
        self.assertIsNone(metrics['input_tokens'])
        self.assertIsNone(metrics['output_tokens'])
        self.assertNotIn('Project Slate', json.dumps(metrics))

    def test_no_second_crew_can_enter(self):
        with crew.exclusive():
            with self.assertRaisesRegex(RuntimeError,'in progress'):
                with crew.exclusive():
                    self.fail('nested crew')

    def test_paused_model_never_called(self):
        with patch.object(crew,'local') as call:
            (crew.STATE/'STOP').touch()
            with self.assertRaisesRegex(RuntimeError,'Paused'):
                crew.capacity()
            call.assert_not_called()

    def simulate(self, responses=None, admit=None):
        fixture = packets()
        responders = responses or {}
        self.calls = []
        self.admissions = []
        self.handoff = []
        pair = threading.Barrier(2, timeout=3)

        def invoke(role, data, handoff):
            if role == 'review':
                self.handoff.append(handoff)
            else:
                pair.wait()
            answer = crew.worker(role, data, handoff, call=responders.get(role, reply(fixture[role])))
            self.calls.append(role)
            return answer

        def gate(n):
            self.admissions.append(n)
            if admit:
                admit(n)

        return crew.run(brief(), 'cli', invoke=invoke, admit=gate)

    def test_parallel_pair_then_independent_review(self):
        report = self.simulate()['receipt']
        self.assertCountEqual(self.calls[:2], ['draft', 'evidence'])
        self.assertEqual(self.calls[2:], ['review'])
        self.assertEqual(self.admissions, [2, 1])
        self.assertEqual(self.handoff, [{k: packets()[k] for k in ('evidence', 'draft')}])
        self.assertEqual(report['state'], 'awaiting_host_check')
        self.assertEqual((report['input_tokens'], report['output_tokens']), (33, 21))
        self.assertIsNone(report['cost_usd'])

    def test_matching_receipt_recall_without_raw_material(self):
        first = self.simulate()['receipt']
        second = self.simulate()['receipt']
        self.assertIsNone(first['previous_id'])
        self.assertEqual(second['previous_id'], first['id'])
        self.assertEqual(crew.status(first['id'], latest=True), first)
        self.assertEqual(crew.status(brief=second['brief'], latest=True), second)
        self.assertIsNone(crew.status(brief=crew.digest({'other': 'topic'}), latest=True))
        raw = b''.join(f.read_bytes() for f in crew.STATE.rglob('*') if f.is_file())
        for marker in (b'Project Slate', b'AB18', b'CD29', b'Use the latest crane', b'original identifier'):
            self.assertNotIn(marker, raw)

    def test_rejected_and_incomplete(self):
        pkt = packets()
        review = {**pkt['review'], 'pass_2': False}
        for role, call, expected in (
                ('review', reply(review), 'rejected'),
                ('review', reply({'lines': [3]}), 'incomplete'),
                ('evidence', reply(pkt['evidence'], finish='length'), 'incomplete')):
            with self.subTest(role=role, expected=expected):
                result = self.simulate({role: call})
                self.assertEqual(result['receipt']['state'], expected)
                self.assertIn('Do not merge', result['next'])
                if role == 'evidence':
                    self.assertNotIn('review', self.calls)

    def test_capacity_stops_each_wave(self):
        for stop in (2, 1):
            def admit(required):
                if required == stop:
                    raise RuntimeError('Reserve foreground capacity. Try again later')
            result = self.simulate(admit=admit)
            self.assertEqual(result['receipt']['state'], 'blocked')
            self.assertEqual(len(self.calls), 0 if stop == 2 else 2)
            self.assertNotIn('review', self.calls)
            self.assertEqual(crew.status(result['receipt']['id'], latest=True), result['receipt'])


if __name__ == '__main__':
    unittest.main()
