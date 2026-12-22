"""The visibility network: is the claimed word legible in these pixels?"""
from pathlib import Path

import numpy as np
import torch
from torch import nn

WEIGHTS = Path(__file__).parent / "model.pt"
FAINTEST = 0.06  # patches with less contrast than this (of full scale) cannot be read, whatever the network says


def block(a, b):
    return nn.Sequential(nn.Conv2d(a, b, 3, padding=1, bias=False), nn.BatchNorm2d(b), nn.ReLU(), nn.MaxPool2d(2))


class VisibilityNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.body = nn.Sequential(nn.Conv2d(3, 24, 5, stride=2, padding=2, bias=False), nn.BatchNorm2d(24), nn.ReLU(),
                                  block(24, 48), block(48, 96), block(96, 96))
        self.head = nn.Sequential(nn.Flatten(), nn.Dropout(0.2), nn.Linear(96 * 2 * 8, 64), nn.ReLU(), nn.Linear(64, 1))

    def forward(self, x):
        # Third channel: the pixels rescaled to full contrast, so shape and strength are separate.
        seen = x[:, :1]
        stretched = seen / seen.amax(dim=(2, 3), keepdim=True).clamp(min=8 / 255)
        return self.head(self.body(torch.cat([x, stretched], 1))).squeeze(1)


def save(model, threshold, path=WEIGHTS):
    torch.save({"state": model.state_dict(), "threshold": float(threshold)}, path)


def load(path=WEIGHTS):
    blob = torch.load(path, map_location="cpu", weights_only=True)
    model = VisibilityNet()
    model.load_state_dict(blob["state"])
    return model.eval(), blob["threshold"]


class Reader(nn.Module):
    """The network and the contrast floor: the probability that a person can read each word."""
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, x):
        return torch.sigmoid(self.model(x)) * (x[:, 0].amax(dim=(1, 2)) >= FAINTEST)


@torch.no_grad()
def visible_probability(model, pairs, batch=512):
    if not len(pairs):
        return np.zeros(0)
    x = torch.from_numpy(np.asarray(pairs, dtype=np.float32))
    return torch.cat([Reader(model)(b) for b in x.split(batch)]).numpy()
