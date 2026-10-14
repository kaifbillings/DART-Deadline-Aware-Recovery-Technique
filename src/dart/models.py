import hashlib

import torch
from PIL import Image
from torchvision.models import ResNet18_Weights, ResNet50_Weights, resnet18, resnet50

SPLITS = ("layer1", "layer2", "layer3")


class SplitResNet:
    def __init__(self, model="resnet18", weights="pretrained", device="cpu"):
        choices = {
            "resnet18": (resnet18, ResNet18_Weights.IMAGENET1K_V1),
            "resnet50": (resnet50, ResNet50_Weights.IMAGENET1K_V2),
        }
        if model not in choices or weights not in ("pretrained", "random"):
            raise ValueError("Unsupported model or weights")
        factory, self.weight_spec = choices[model]
        with torch.random.fork_rng(devices=[]):
            torch.manual_seed(0)
            self.model = factory(weights=self.weight_spec if weights == "pretrained" else None)
        digest = hashlib.sha256()
        for name, tensor in self.model.state_dict().items():
            digest.update(name.encode())
            digest.update(str(tensor.dtype).encode())
            digest.update(str(tuple(tensor.shape)).encode())
            digest.update(tensor.cpu().contiguous().numpy().tobytes())
        self.identity = {
            "model": model,
            "weights": str(self.weight_spec) if weights == "pretrained" else "random_seed_0",
            "state_sha256": digest.hexdigest(), "precision": "float32",
        }
        self.device = torch.device(device)
        self.model.eval().to(self.device)

    def shape(self, split):
        if split not in SPLITS:
            raise ValueError("Split must be a complete layer1, layer2, or layer3 stage")
        factor = 1 if self.identity["model"] == "resnet18" else 4
        return {"layer1": (1, 64 * factor, 56, 56),
                "layer2": (1, 128 * factor, 28, 28),
                "layer3": (1, 256 * factor, 14, 14)}[split]

    @torch.inference_mode()
    def full(self, x):
        return self.model(x.to(self.device))

    @torch.inference_mode()
    def prefix(self, x, split):
        self.shape(split)
        m = self.model
        x = m.maxpool(m.relu(m.bn1(m.conv1(x.to(self.device)))))
        for name in ("layer1", "layer2", "layer3"):
            x = getattr(m, name)(x)
            if name == split:
                return x
        raise AssertionError("Unreachable split")

    @torch.inference_mode()
    def suffix(self, x, split):
        if tuple(x.shape) != self.shape(split):
            raise ValueError("Activation shape does not match model and split")
        x = x.to(self.device)
        stages = ("layer1", "layer2", "layer3", "layer4")
        for name in stages[stages.index(split) + 1:]:
            x = getattr(self.model, name)(x)
        return self.model.fc(torch.flatten(self.model.avgpool(x), 1))

    def input(self, image=None, seed=0):
        if image:
            with Image.open(image) as im:
                return self.weight_spec.transforms()(im.convert("RGB")).unsqueeze(0)
        return torch.randn((1, 3, 224, 224), generator=torch.Generator().manual_seed(seed))
