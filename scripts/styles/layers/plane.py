"""Geometry of the stack: lon/lat -> unit square -> tilted plane."""
import math
import numpy as np
from matplotlib.transforms import Affine2D


class Frame:
    """The mapped area as a unit-wide rectangle (height follows the real proportions)."""

    def __init__(self, bbox):
        self.w, self.s, self.e, self.n = bbox
        mid = math.radians((self.s + self.n) / 2)
        self.height = (self.n - self.s) / ((self.e - self.w) * math.cos(mid))

    def to_unit(self, lonlat):
        a = np.asarray(lonlat, float)
        return np.column_stack([(a[:, 0] - self.w) / (self.e - self.w),
                                (a[:, 1] - self.s) / (self.n - self.s) * self.height])


class Stack:
    def __init__(self, shear, squash, gap):
        self.shear, self.squash, self.gap = shear, squash, gap

    def transform(self, level):
        return Affine2D.from_values(1, 0, self.shear, self.squash, 0, level * self.gap)

    def project(self, xy, level):
        return self.transform(level).transform(np.atleast_2d(xy))
