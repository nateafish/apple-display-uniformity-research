"""Synthetic controls for the optional counterfactual, no display access."""
import unittest
import numpy as np
from bcal_camera import NEAR
from bcal_direction import proxy, sign_extend, knee_unpack, stats


class Direction(unittest.TestCase):
    def test_unpack(self):
        x = np.arange(-4096,4096,dtype=np.int32)
        np.testing.assert_array_equal(sign_extend(x & 8191,13),x)
        np.testing.assert_array_equal(knee_unpack(x),np.where(x>=0,x,x-12288))

    def test_reverse_and_recover(self):
        g = np.zeros((36,56,6))
        g[:,:28,2:] = 100
        taps = np.array([1000,2000,3000,4000])
        pred = proxy(g,taps)
        np.testing.assert_allclose(proxy(g[:,::-1],taps),-pred)
        ans = stats(pred,pred[...,0],NEAR)
        self.assertEqual(ans['observed_pct'],10)
        self.assertEqual(ans['removed_abs_mean_pct'][0],0)
        self.assertEqual(ans['opposite_removed_mean_pct'][0],21)

    def test_double_axis_not_folded_in(self):
        g = np.zeros((36,56,6))
        g[:,:28,:2] = -50
        np.testing.assert_array_equal(proxy(g,np.arange(1,8)),np.zeros((36,28,4)))

    def test_no_silent_clipping(self):
        g = np.zeros((36,56,6))
        g[...,2] = -200
        with self.assertRaises(ValueError):
            proxy(g,np.array([100,200,300,400]))


if __name__ == '__main__':
    unittest.main()
