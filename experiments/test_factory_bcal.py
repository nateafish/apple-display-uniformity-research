"""No device, camera or FactoryData needed."""
import struct
import unittest
import numpy as np
from factory_bcal import bcal, children, payload, split_adcl
from bcal_camera import CORE, NEAR, holdout, mirror, residual, weights, tiles


class Tests(unittest.TestCase):
    def test_tlv(self):
        self.assertEqual(children(b'\x04\x81\x80'+bytes(128)), [(4,bytes(128))])
        for bad in [b'\x04', b'\x04\x80', b'\x04\x81\x01a', b'\x04\x82\x01', b'\x04\x02a']:
            with self.assertRaises(ValueError):
                children(bad)
        inner = b'\x16\x00\x16\x04ADCL\x16\x00\x04\x01x'
        outer = b'\x16\x00\x30'+bytes([len(inner)])+inner+b'\xa0\x00'
        wrapper = b'\x30'+bytes([len(outer)])+outer
        self.assertEqual(payload(wrapper),b'x')
        with self.assertRaises(ValueError):
            payload(wrapper.replace(b'ADCL',b'ABCD'))

    def test_blocks(self):
        def header(tag,v,n=3):
            return struct.pack('<4sII',tag[::-1],v<<16,n)
        body = header(b'BCAL',1)+header(b' PRC',2)*72+header(b'PSFM',2)+header(b'PSFA',4)
        good = header(b'ADCL',3,len(body)//4+3)+body
        self.assertEqual(len(split_adcl(good)[b' PRC']),72)
        for bad in [good[:-4],good+bytes(4),good[:12]+header(b'BCAL',1,0)+body[12:]]:
            with self.assertRaises(ValueError):
                split_adcl(bad)

    def test_signed_samples(self):
        header = bytes(214)+bytes([4,1,2])+struct.pack('<7H',1,2,3,4,1,1,2)
        data = np.arange(-1,36*56*6-1,dtype='<i2').tobytes()
        valid = header+data+b'\0'
        g,offset = bcal(valid)
        self.assertEqual((offset,g[0,0,0],g[1,1,2]),(231,-1,343))
        for bad in (valid[:-2],valid[:-1]+b'x',valid[:214]+b'\xff'+valid[215:],
                    valid[:217]+bytes(4)+valid[221:]):
            with self.assertRaises(ValueError):
                bcal(bad)

    def test_pairing(self):
        np.testing.assert_array_equal(mirror(np.arange(56)[None,:])[0],-1-2*np.arange(28))
        np.testing.assert_allclose(weights(np.arange(96,576,60),36,1964).sum(1),1)
        g = np.random.default_rng(1).normal(size=(36,56,6))
        self.assertEqual(tiles(mirror(g))['A']['pairs'],72)
        np.testing.assert_allclose(residual(np.add.outer(np.arange(8),np.arange(10))),0)

    def test_holdout(self):
        d = np.random.default_rng(2).normal(size=(36,28,6))
        q = np.add.outer(np.arange(36),np.arange(28))+d[...,2]
        self.assertEqual(q[CORE].size,800)
        result = holdout(d,q)
        self.assertEqual((result['train'],result['test'],result['position_s3']),(680,80,0.0))
        q[NEAR] += 7
        self.assertEqual(holdout(d,q)['position_s3'],7.0)


if __name__ == '__main__':
    unittest.main()
