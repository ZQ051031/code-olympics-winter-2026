# Cronwise terminal demo (about 2 minutes)

Start at the repository root on a machine with Python 3.9+ and system IANA
time-zone data. No installation is needed.

### 0:00 — Validate and explain

Say: “Cronwise is a Precision entry. This expression is not just for Friday
the 13th: it fires on every Friday **or** every 13th, with no duplicate when
those coincide.”

```sh
python3 -m cronwise validate '0 9 13 * FRI'
python3 -m cronwise explain '0 9 13 * FRI'
```

### 0:30 — Predict runs through a clock change

```sh
python3 -m cronwise next '30 1 * * *' --from '2024-11-03T04:00Z' \
  --tz America/New_York --count 2 --json
```

Point to the two `01:30` entries, one with `-04:00` and one with `-05:00`.
They are different instants an hour apart. During a spring-forward gap,
Cronwise instead skips the missing wall time.

### 1:00 — Reject hostile input

```sh
python3 -m cronwise validate '*/0 * * * *'
echo "exit: $?"
python3 -m cronwise validate '0 0 30 FEB *'
echo "exit: $?"
```

Point out the field and token in both errors, including “never runs” for
February 30. Both exit with status 2, without a traceback.

### 1:30 — Run the judges’ test command

```sh
python3 -m unittest discover -s tests -v
```

Point out the final `OK` and the named cases for clock changes, malformed
inputs, and the independent UTC minute-by-minute oracle.
