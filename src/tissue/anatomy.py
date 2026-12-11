"""Symbolic 'anatomy' readout for an elongated fragment (anterior = column 0).

Following the depolarized-anterior finding in planaria (Durant et al. 2017), a depolarized domain
at an end of the fragment is read as a head organizer. This is a readout convention, not a model of
head formation."""
import numpy as np

from .model import binarize

FRAG_H, FRAG_W = 12, 36
END = 4  # columns that count as an end


def head_flags(V):
    b = binarize(V)
    ant = b[..., :, :END].mean(axis=(-1, -2)) >= 0.5
    post = b[..., :, -END:].mean(axis=(-1, -2)) >= 0.5
    return ant, post


def classify(V):
    ant, post = head_flags(V)
    ant, post = np.atleast_1d(ant), np.atleast_1d(post)
    out = np.empty(ant.shape, dtype=object)
    out[ant & ~post] = "one head"
    out[ant & post] = "two heads"
    out[~ant & ~post] = "no head"
    out[~ant & post] = "reversed"
    return out


def one_head_pattern(depth=6, H=FRAG_H, W=FRAG_W):
    pat = np.zeros((H, W)); pat[:, :depth] = 1
    return pat
