import json
import unittest
from unittest.mock import patch
from lesovod_bridge import publisher as p


def polygon(uid=1):
    return dict(type='Feature', properties=dict(uid=uid, num_lch=1),
                geometry=dict(type='Polygon', coordinates=[[[1,1],[2,1],[2,2],[1,1]]]))


class TestPublish(unittest.TestCase):
    def test_no_delete_on_old_server_or_broken_connection(self):
        old = ['A']
        def transport(method, url, headers, data=None):
            if url.endswith('/lesnichestva'):
                return 200, '{"A":1}'
            if url.endswith('/batches'):
                return 200, json.dumps([dict(batch_id='old', layer_name=p.LAYER_NAME, lesnichestvo='A')])
            if method == 'DELETE':
                old.clear()
                return 200, '{}'
            raise p.PublishError('Обрыв')
        with patch.object(p, '_request', transport), self.assertRaises(p.PublishError):
            p.publish('https://lab.invalid', 'test', [polygon()])
        self.assertEqual(old, ['A'])

    def test_real_http_404(self):
        from urllib.error import HTTPError
        with patch.object(p.urlrequest, 'urlopen', side_effect=HTTPError(
                'https://lab.invalid',404,'not found',{},None)) as urlopen:
            with self.assertRaisesRegex(p.PublishError, 'Обновите сервер'):
                p.publish('https://lab.invalid','test',[polygon()])
            self.assertEqual(urlopen.call_count,1)
            self.assertEqual(urlopen.call_args.args[0].method,'GET')

    def test_post_404(self):
        from urllib.error import HTTPError
        with patch.object(p,'fetch_lesnichestva',return_value={'А':'1'}), patch.object(
                p.urlrequest, 'urlopen', side_effect=HTTPError(
                    'https://lab.invalid',404,'not found',{},None)) as urlopen:
            with self.assertRaisesRegex(p.PublishError, 'Обновите сервер'):
                p.publish('https://lab.invalid','test',[polygon()],expected='a')
            self.assertEqual(urlopen.call_count,1)

    def test_retry_then_intentional_resend(self):
        sent = []
        def transport(method, url, headers, data=None):
            if url.endswith('/revision'):
                return 200, '{"protocol":1,"revision":"a"}'
            if url.endswith('/lesnichestva'):
                return 200, '{"A":1}'
            self.assertEqual(method,'POST')
            sent.append(data)
            if len(sent)==1:
                raise ConnectionResetError
            return 200,json.dumps(dict(operation_id=str(p.uuid.UUID(json.loads(data)['operation_id'])),
                                       published={'1':1},revision='b'))
        with patch.object(p,'_request',transport):
            for _ in range(2):
                result = p.publish('https://lab.invalid','test',[polygon()])
                self.assertEqual(result['skipped'],[])
        self.assertEqual(sent[0],sent[1])
        self.assertNotEqual(json.loads(sent[1])['operation_id'],json.loads(sent[2])['operation_id'])

    def test_incomplete(self):
        missing = polygon()
        missing['properties'] = {}
        with patch.object(p,'fetch_lesnichestva',return_value={'A':'1'}), patch.object(p,'_request') as req:
            for features in [[],[polygon(),missing]]:
                with self.assertRaises(p.PublishError):
                    p.publish('https://lab.invalid','test',features,expected='a')
            req.assert_not_called()
