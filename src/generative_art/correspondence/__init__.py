"""Dense patch correspondences from a frozen DINOv3, used to guide a geometric warp between two images.

Not a generative model: every output pixel is a resampled pixel of A or B (or the neutral canvas).
"""

LABEL = "DINOv3 correspondence warp (not generated)"
