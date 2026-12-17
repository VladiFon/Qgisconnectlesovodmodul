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
