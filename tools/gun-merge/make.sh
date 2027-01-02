# bash make.sh <plugin snapshot> <profile> <work folder> : survey, build and compare. Then lists.py and package.py, see README
set -e
set -o pipefail
cd "$(dirname "$0")/tools"; PY=${PY:-python3}
S=$1; P=$2; W=$3
rm -rf "$W/merge" "$W/pack"; mkdir -p "$W"
$PY survey.py "$S" "$P" "$W/survey.json" > "$W/survey.log"
$PY build.py "$S" "$P" "$W/survey.json" ../ids.json "$W/merge" ../guns.txt > "$W/build.log"
$PY verify.py "$S" "$P" "$W/survey.json" "$W/merge" ../guns.txt | tee "$W/verify.log" | tail -5
