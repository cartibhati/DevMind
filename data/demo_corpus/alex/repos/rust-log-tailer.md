# Rust Log Tailer
**Timeframe:** 2025-04-03 -> 2025-05-22 (28 commits)

## Description
A zero-allocation streaming log tailer and regex filter written in Rust using Tokio async I/O. Designed for inspecting multi-gigabyte container logs in terminal sessions.

## Tech Stack
* Rust, Tokio, Clap, Regex

## Key Outcome
Sustained 1.4 GB/s line-filtering throughput on NVMe storage with under 18 MB resident memory.

