from __future__ import annotations


GAUSSIAN_DEFAULT_ANISOTROPY = 1.0
GAUSSIAN_DEFAULT_BLEND_WIDTH = 0.18
GAUSSIAN_DEFAULT_CENTER = 0.5
GAUSSIAN_DEFAULT_SIGMA = 0.18
GAUSSIAN_DEFAULT_STRENGTH = 1.0
GAUSSIAN_MIN_TRANSITION_CELLS = 2.0
GAUSSIAN_SPACING_EPSILON = 1.0e-7
GAUSSIAN_LOCAL_DESCRIPTION = "Gaussian RBF influence blends resolved and broad transition partitions."
GAUSSIAN_LOCAL_EQUATION = (
    "G(x)=exp(-||x-c||^2/(2*sigma^2)); "
    "w=(1-clamp(A*G,0,1))*w_min+clamp(A*G,0,1)*w_W."
)
GAUSSIAN_LOCAL_NOTE = (
    "The Gaussian is a direct RBF partition coefficient between a grid-resolved handoff "
    "and the requested broad transition, preserving both structures at corridor endpoints."
)
