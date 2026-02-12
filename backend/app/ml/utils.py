"""
ML Utilities

Shared utility functions for the ML module.
"""

import torch


def get_device() -> torch.device:
    """Get the best available compute device.

    Returns the most capable device available in order of preference:
    CUDA (NVIDIA GPU) > MPS (Apple Silicon) > CPU.

    Returns:
        torch.device: The best available device.
    """
    if torch.cuda.is_available():
        return torch.device("cuda")
    elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return torch.device("mps")
    else:
        return torch.device("cpu")
