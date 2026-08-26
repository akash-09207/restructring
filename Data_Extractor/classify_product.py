"""
Zero-shot product category classifier using OpenAI CLIP.
Classifies a product image as: edible / electronic / cosmetic

No training data needed — CLIP matches the image against text descriptions
of each category and picks the closest match.

Setup:
    pip install torch torchvision ftfy regex tqdm
    pip install git+https://github.com/openai/CLIP.git

Usage:
    python classify_product.py path/to/image.jpg
"""

import sys
import torch
import clip
from PIL import Image

device = "cuda" if torch.cuda.is_available() else "cpu"
model, preprocess = clip.load("ViT-B/32", device=device)

# Multiple text prompts per class improve robustness — CLIP averages
# the embeddings, which smooths out noise from any single phrasing.
CATEGORY_PROMPTS = {
    "edible": [
        "a photo of a food product package",
        "a packet of biscuits or snacks",
        "a food item wrapped in plastic packaging",
        "a bottle of cooking oil or beverage",
        "a bag of grains, rice, or pulses",
    ],
    "electronic": [
        "a photo of an electronic device or gadget",
        "a packaged electronic appliance",
        "a phone charger or cable in its box",
        "an electronic device with a screen or buttons",
        "a battery or electronic accessory package",
    ],
    "cosmetic": [
        "a photo of a cosmetic or personal care product",
        "a tube of cream, lotion, or toothpaste",
        "a bottle of shampoo or skincare product",
        "a soap bar or bathing product",
        "a makeup or beauty product package",
    ],
}


def build_text_features():
    """Encode all prompts and average per category into one embedding each."""
    category_embeddings = {}
    with torch.no_grad():
        for category, prompts in CATEGORY_PROMPTS.items():
            tokens = clip.tokenize(prompts).to(device)
            features = model.encode_text(tokens)
            features = features / features.norm(dim=-1, keepdim=True)
            category_embeddings[category] = features.mean(dim=0)
    return category_embeddings


def classify(image_path: str):
    image = preprocess(Image.open(image_path).convert("RGB")).unsqueeze(0).to(device)

    with torch.no_grad():
        image_features = model.encode_image(image)
        image_features = image_features / image_features.norm(dim=-1, keepdim=True)

    category_embeddings = build_text_features()

    scores = {}
    for category, text_feat in category_embeddings.items():
        similarity = (image_features @ text_feat.unsqueeze(1)).item()
        scores[category] = similarity

    # softmax over the raw similarities to get interpretable confidence %
    sims = torch.tensor(list(scores.values()))
    probs = torch.softmax(sims * 100, dim=0)  # *100 sharpens CLIP's cosine sims
    results = dict(zip(scores.keys(), probs.tolist()))

    predicted = max(results, key=results.get)
    return predicted, results


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python classify_product.py <image_path>")
        sys.exit(1)

    image_path = sys.argv[1]
    predicted, results = classify(image_path)

    print(f"\nImage: {image_path}")
    print(f"Predicted category: {predicted.upper()}\n")
    print("Confidence breakdown:")
    for category, prob in sorted(results.items(), key=lambda x: -x[1]):
        print(f"  {category:12s}: {prob*100:5.1f}%")
