"""
DEMO SCRIPT 2: Model Classification Demonstration
Shows: Trained CNN Model → Signal Classification

Run this to demonstrate the AI classification capability.
This is what you'll show in Slide 3: "The Intelligent Core"

NOTE: This script will work in two modes:
1. If model is trained: Load and use it
2. If model not trained: Show model architecture and explain training process
"""

import sys
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.models.cnn_classifier import CNNClassifier
from src.data_preprocessing.load_data import create_synthetic_dataset, load_dataset, partition_dataset
from src.data_preprocessing.create_spectrograms import batch_iq_to_spectrograms

def demo_model_classification():
    """
    Demonstrate model classification:
    1. Load or create model
    2. Prepare test samples
    3. Run inference
    4. Show predictions with confidence
    """
    print("=" * 60)
    print("DEMO: AI Model - Signal Classification")
    print("=" * 60)
    print()
    
    # Check if we have a trained model
    checkpoint_dir = Path('checkpoints')
    model_files = list(checkpoint_dir.glob('*.pth')) if checkpoint_dir.exists() else []
    
    # Step 1: Prepare data
    print("Step 1: Preparing test signals...")
    print("-" * 60)
    
    # Create a small test dataset
    synthetic_dir = Path('data/synthetic')
    synthetic_dir.mkdir(exist_ok=True, parents=True)
    
    # Check if synthetic data exists, if not create it
    if not list(synthetic_dir.glob('*.pkl')):
        print("  Creating synthetic test dataset...")
        from src.data_preprocessing.load_data import create_synthetic_dataset
        create_synthetic_dataset(str(synthetic_dir), num_samples=50, seed=42)
    
    dataset = load_dataset(str(synthetic_dir))
    train_set, val_set, test_set = partition_dataset(dataset, train_ratio=0.6, val_ratio=0.2, seed=42)
    
    # Get unique modulations
    modulations = sorted(set(s['modulation'] for s in dataset))
    mod_to_label = {mod: idx for idx, mod in enumerate(modulations)}
    label_to_mod = {idx: mod for mod, idx in mod_to_label.items()}
    
    print(f"✓ Test dataset prepared")
    print(f"  - Total samples: {len(dataset)}")
    print(f"  - Test samples: {len(test_set)}")
    print(f"  - Modulation classes: {modulations}")
    print(f"  - Number of classes: {len(modulations)}")
    print()
    
    # Step 2: Convert to spectrograms
    print("Step 2: Converting signals to spectrograms...")
    print("-" * 60)
    
    # Take first 5 test samples for demo
    demo_samples = test_set[:5]
    test_specs = batch_iq_to_spectrograms(demo_samples, n_fft=256)
    
    # Normalize
    spec_min, spec_max = test_specs.min(), test_specs.max()
    test_specs_norm = (test_specs - spec_min) / (spec_max - spec_min + 1e-8)
    
    # Add channel dimension
    test_specs_norm = test_specs_norm[:, np.newaxis, :, :]
    
    print(f"✓ Spectrograms prepared")
    print(f"  - Shape: {test_specs_norm.shape}")
    print(f"  - Normalized: [0, 1]")
    print()
    
    # Step 3: Initialize or load model
    print("Step 3: Initializing CNN model...")
    print("-" * 60)
    
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    num_classes = len(modulations)
    
    model = CNNClassifier(in_channels=1, num_classes=num_classes, dropout_rate=0.5)
    model = model.to(device)
    
    # Try to load trained weights
    if model_files:
        try:
            latest_model = max(model_files, key=lambda p: p.stat().st_mtime)
            model.load_state_dict(torch.load(latest_model, map_location=device))
            print(f"✓ Loaded trained model from: {latest_model.name}")
            print(f"  - Model is ready for inference!")
        except Exception as e:
            print(f"⚠ Could not load model weights: {e}")
            print(f"  - Using untrained model (for architecture demo)")
    else:
        print("⚠ No trained model found")
        print("  - Showing model architecture")
        print("  - Model needs training (see notebooks/02_model_training.ipynb)")
    
    # Count parameters
    total_params = sum(p.numel() for p in model.parameters())
    trainable_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    
    print(f"✓ Model architecture:")
    print(f"  - Total parameters: {total_params:,}")
    print(f"  - Trainable parameters: {trainable_params:,}")
    print(f"  - Output classes: {num_classes}")
    print(f"  - Device: {device}")
    print()
    
    # Step 4: Run inference
    print("Step 4: Running inference on test samples...")
    print("-" * 60)
    
    model.eval()
    test_tensor = torch.FloatTensor(test_specs_norm).to(device)
    
    with torch.no_grad():
        outputs = model(test_tensor)
        probabilities = torch.nn.functional.softmax(outputs, dim=1)
        predicted_classes = torch.argmax(outputs, dim=1)
        confidence_scores = torch.max(probabilities, dim=1)[0]
    
    # Convert to numpy
    predicted_classes = predicted_classes.cpu().numpy()
    confidence_scores = confidence_scores.cpu().numpy()
    probabilities = probabilities.cpu().numpy()
    
    # Get true labels
    true_labels = [mod_to_label[s['modulation']] for s in demo_samples]
    
    print("\nClassification Results:")
    print("-" * 60)
    print(f"{'Sample':<8} {'True':<12} {'Predicted':<12} {'Confidence':<12} {'Match':<8}")
    print("-" * 60)
    
    correct = 0
    for i in range(len(demo_samples)):
        true_mod = demo_samples[i]['modulation']
        pred_mod = label_to_mod[predicted_classes[i]]
        conf = confidence_scores[i]
        match = "✓" if predicted_classes[i] == true_labels[i] else "✗"
        
        if match == "✓":
            correct += 1
        
        print(f"{i+1:<8} {true_mod:<12} {pred_mod:<12} {conf*100:>10.1f}%   {match:<8}")
    
    print("-" * 60)
    accuracy = correct / len(demo_samples) * 100
    print(f"Accuracy on demo samples: {accuracy:.1f}% ({correct}/{len(demo_samples)})")
    print()
    
    # Step 5: Show detailed prediction for first sample
    print("Step 5: Detailed prediction breakdown (Sample 1)...")
    print("-" * 60)
    
    sample_idx = 0
    print(f"True Modulation: {demo_samples[sample_idx]['modulation']}")
    print(f"SNR: {demo_samples[sample_idx]['snr']} dB")
    print()
    print("Prediction Probabilities:")
    print("-" * 40)
    
    probs = probabilities[sample_idx]
    sorted_indices = np.argsort(probs)[::-1]
    
    for rank, idx in enumerate(sorted_indices[:5], 1):
        mod_name = label_to_mod[idx]
        prob = probs[idx] * 100
        bar = "█" * int(prob / 2)
        print(f"{rank}. {mod_name:<12} {prob:>6.2f}% {bar}")
    
    print()
    
    # Summary
    print("=" * 60)
    print("MODEL SUMMARY")
    print("=" * 60)
    print("✓ CNN Architecture: 4-layer convolutional network")
    print("✓ Input: Spectrograms (2D frequency-time images)")
    print("✓ Output: Modulation class probabilities")
    print("✓ Capability: Classifies RF signal modulations")
    print()
    
    if model_files:
        print("✅ Model is trained and ready for deployment!")
    else:
        print("ℹ️  Model architecture is ready. Training required for full accuracy.")
        print("   Run notebooks/02_model_training.ipynb to train the model.")
    
    print("=" * 60)
    
    return model, demo_samples, predicted_classes, confidence_scores


if __name__ == "__main__":
    try:
        model, samples, preds, confs = demo_model_classification()
        print("\n✅ Classification demo completed successfully!")
    except Exception as e:
        print(f"\n❌ Error during demo: {e}")
        import traceback
        traceback.print_exc()

