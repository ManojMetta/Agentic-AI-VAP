# Thermal Protection and TVS Clamp Specification

## 1. Purpose
This document defines additional thermal and transient voltage protection considerations for the IoT motor controller.

## 2. TVS Clamp Protection
Transient Voltage Suppression (TVS) devices help protect MOSFETs against short-duration voltage spikes.

- IRF540N maximum VDS: 100 V.
- Target maximum inductive ringing: 85 V.
- Voltage excursions approaching or exceeding the design target should generate a warning.

## 3. Thermal Protection
- Continuous junction temperature target: Below 85°C.
- Temperature readings above 85°C must be flagged.
- Rapid temperature increases should be investigated for possible thermal runaway.

## 4. Heatsink Derating
The thermal performance of a heatsink depends on ambient temperature, airflow and thermal resistance.

The estimated junction temperature should be calculated using:

Tj = Ta + (P × RθJA)

Where:
- Tj = Junction temperature.
- Ta = Ambient temperature.
- P = Power dissipation.
- RθJA = Junction-to-ambient thermal resistance.

## 5. Monitoring Recommendations
The IoT monitoring agent should:
- Identify abnormal voltage excursions.
- Monitor temperature limits.
- Detect low supply voltage.
- Assign maintenance priorities.
- Record detected faults in a diagnostic report.