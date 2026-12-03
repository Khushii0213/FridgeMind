#!/usr/bin/env python3
"""Fine-tune a YOLO detector for refrigerator storage containers."""

from argparse import ArgumentParser
import json
import math
import os
from pathlib import Path
import shutil


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, required=True)
    parser.add_argument('--weights', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--project', type=Path, default=Path('work/container-training/runs'))
    parser.add_argument('--epochs', type=int, default=16)
    parser.add_argument('--imgsz', type=int, default=416)
    parser.add_argument('--batch', type=int, default=12)
    parser.add_argument('--device', default='cpu')
    parser.add_argument('--freeze', type=int, default=10)
    parser.add_argument('--threads', type=int, default=6)
    parser.add_argument('--seed', type=int, default=510)
    parser.add_argument('--metrics', type=Path)
    args = parser.parse_args()
    for path in (args.dataset, args.weights):
        if not path.is_file():
            parser.error(f'Missing input: {path}')
    if args.epochs < 1 or args.imgsz < 160 or args.batch < 1 or args.threads < 1:
        parser.error('Set positive epochs, batch size and thread count, and use an image size of at least 160.')
    if args.output.suffix != '.pt' or args.output.resolve() == args.weights.resolve():
        parser.error('Choose a new .pt destination for the fine-tuned checkpoint.')

    # Keep any dependency configuration in the training workspace and avoid runtime auto-installation.
    project = args.project.resolve()
    os.environ.setdefault('YOLO_CONFIG_DIR', str(project.parent / 'ultralytics'))
    os.environ.setdefault('MPLCONFIGDIR', str(project.parent / 'matplotlib'))
    os.environ.setdefault('XDG_CACHE_HOME', str(project.parent / 'cache'))
    os.environ.setdefault('YOLO_AUTOINSTALL', 'false')
    if args.device == 'mps':
        os.environ.setdefault('PYTORCH_ENABLE_MPS_FALLBACK', '1')
    import torch
    from ultralytics import YOLO

    torch.set_num_threads(args.threads)
    if args.device == 'mps' and not torch.backends.mps.is_available():
        parser.error('Metal is unavailable in this process. Try --device cpu.')

    model = YOLO(str(args.weights.resolve()))
    result = model.train(
        data=str(args.dataset.resolve()), epochs=args.epochs, imgsz=args.imgsz, batch=args.batch,
        device=args.device, workers=0, project=str(project), name='fridge-containers',
        seed=args.seed, freeze=args.freeze, patience=args.epochs, save=True, plots=False,
        optimizer='AdamW', lr0=.003, nbs=args.batch, cos_lr=True, warmup_epochs=1, close_mosaic=0,
        amp=False, deterministic=args.device == 'cpu', cache=False,
        mosaic=.15, mixup=0, degrees=3, scale=.18, translate=.07, fliplr=.4,
    )
    checkpoint = Path(model.trainer.best)
    if not checkpoint.is_file():
        raise RuntimeError('Training completed without a best checkpoint.')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    staged = args.output.with_name(args.output.name + '.tmp')
    shutil.copy2(checkpoint, staged)
    staged.replace(args.output)

    metrics = {key: float(value) for key, value in result.results_dict.items() if math.isfinite(float(value))}
    report = {'checkpoint': str(args.output.resolve()), 'run': str(model.trainer.save_dir), 'validation': metrics}
    if args.metrics:
        args.metrics.parent.mkdir(parents=True, exist_ok=True)
        args.metrics.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
