# bash make.sh <plugin snapshot> <profile> <work folder> : survey, build, compare and package the five-gun trial
set -eo pipefail
cd "$(dirname "$0")/tools"; PY=${PY:-python3}
S=$1; P=$2; W=$3; G=(mwiim4.esp remington870.esp cw9mmpistol.esp groza.esp "m1 carbine.esp")
rm -rf "$W/trial" "$W/pack"; mkdir -p "$W"
$PY survey.py "$S" "$P" "$W/survey.json" > "$W/survey.log"
$PY build.py "$S" "$P" "$W/survey.json" ../ids-trial.json "$W/trial" "${G[@]}" > "$W/build.log"
$PY verify.py "$S" "$P" "$W/survey.json" "$W/trial" "${G[@]}" | tee "$W/verify.log" | tail -5
$PY package.py "$S" "$P" "$W/survey.json" ../ids-trial.json "$W/trial" "$W/pack" "Remington870.esp,Groza.esp,M1 Carbine.esp" "${G[@]}"
