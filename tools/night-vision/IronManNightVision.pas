unit IronManNightVision;

uses ClaudeMasters;

const
  OutputName = 'IronManNightVision.esp';

var
  report, plan, seen: TStringList;
  patch, oldOn, oldOff, newOn, newOff: IInterface;

procedure Require(ok: Boolean; msg: string);
begin
  if not ok then raise Exception.Create(msg);
end;

function Col(line: string; idx: integer): string;
var i, p: integer;
begin
  for i := 1 to idx do begin
    p := Pos(#9, line);
    Require(p > 0, 'missing column');
    Delete(line, 1, p);
  end;
  Result := Copy(line, 1, Pos(#9, line + #9) - 1);
end;

function AtPath(e: IInterface; path: string): IInterface;
begin
  Result := ElementByPath(e, path);
  Require(Assigned(Result), 'missing ' + path);
end;

function Winner(plugin, sig: string; id: integer): IInterface;
var i, j: integer;
    grp, rec: IInterface;
begin
  Result := nil;
  for i := 0 to FileCount - 1 do
    if SameText(GetFileName(FileByIndex(i)), plugin) then begin
      grp := GroupBySignature(FileByIndex(i), sig);
      for j := 0 to ElementCount(grp) - 1 do begin
        rec := ElementByIndex(grp, j);
        if IsMaster(rec) and ((FormID(rec) and $FFFFFF) = id) then begin
          Result := WinningOverride(rec);
          Require(Assigned(Result), 'no winner');
          Require(not GetIsDeleted(Result), 'deleted winner');
          Exit;
        end;
      end;
    end;
  Require(False, 'missing ' + plugin + ' ' + IntToHex(id, 6));
end;

function CopyWinner(src: IInterface; asNew: Boolean): IInterface;
begin
  AllowMaster(GetFileName(GetFile(src)));
  AllowMastersOf(GetFile(src));
  SafeAddMasters(src, patch, False);
  Result := wbCopyElementToFile(src, patch, asNew, True);
  Require(Assigned(Result), 'copy failed');
  Require(IsMaster(Result) = asNew, 'unexpected copy type');
  if asNew then Require((FormID(Result) and $FFFFFF) >= $800, 'new form below the light range');
end;

function Filter(line: string): IInterface;
var src: IInterface;
    key, dest: string;
begin
  key := Col(line, 1) + ':' + Col(line, 2);
  Require(seen.IndexOf(key) < 0, 'duplicate ' + key);
  seen.Add(key);
  report.Add(key + ' ' + Col(line, 3));
  src := Winner(Col(line, 1), 'IMAD', StrToInt('$' + Col(line, 2)));
  Require(GetFileName(GetFile(src)) = Col(line, 4), 'winner changed');
  Require(EditorID(src) = Col(line, 3), 'editor ID changed');
  dest := Col(line, 5);
  if key = 'Fallout4.esm:1E5DC3' then begin
    Require(dest = 'IronManNightPersonFadeOn', 'expected intro copy');
    oldOn := src;
    newOn := CopyWinner(src, True);
    Result := newOn;
  end else if key = 'Fallout4.esm:1E5DC2' then begin
    Require(dest = 'IronManNightPersonFadeOff', 'expected outro copy');
    oldOff := src;
    newOff := CopyWinner(src, True);
    Result := newOff;
  end else begin
    Require(dest = '-', 'unexpected new form');
    Result := CopyWinner(src, False);
    Require(EditorID(Result) = EditorID(src), 'renamed override');
    Exit;
  end;
  SetElementEditValues(Result, 'EDID', dest);
  Require(EditorID(Result) = dest, 'copy name failed');
end;

procedure WriteNumber(e: IInterface; number, tolerance: Double);
begin
  SetNativeValue(e, number);
  Require(Abs(GetNativeValue(e) - number) <= tolerance, 'readback ' + FullPath(e));
end;

procedure ClearCurve(rec: IInterface; line: string);
var curve: IInterface;
    i: integer;
begin
  curve := AtPath(rec, Col(line, 1));
  Require(ElementCount(curve) = StrToInt(Col(line, 2)), 'blur key count changed');
  { Also clear duplicate and negative-time keys without depending on sort order. }
  for i := 0 to ElementCount(curve) - 1 do
    WriteNumber(AtPath(ElementByIndex(curve, i), 'Value'), 0, 0.00001);
end;

procedure Tune(rec: IInterface; line: string);
var curve, frame, value: IInterface;
    idx: integer;
    scale, tolerance: Double;
begin
  curve := AtPath(rec, Col(line, 1));
  idx := StrToInt(Col(line, 2));
  Require(idx < ElementCount(curve), 'missing key');
  frame := ElementByIndex(curve, idx);
  Require(Abs(GetNativeValue(AtPath(frame, 'Time')) - StrToInt(Col(line, 4)) / 1000000) < 0.00001, 'time changed');
  value := AtPath(frame, Col(line, 3));
  { xEdit shows tint color floats as 0..255, rounded to a whole number. The plan holds 0..1. }
  scale := 1;
  tolerance := 0.00001;
  if Pos('Value\', Col(line, 3)) = 1 then begin
    scale := 255;
    tolerance := 0.501;
  end;
  Require(Abs(GetNativeValue(value) - scale * StrToInt(Col(line, 5)) / 1000000) <= tolerance, 'value changed ' + FullPath(value));
  WriteNumber(value, scale * StrToInt(Col(line, 6)) / 1000000, tolerance);
end;

procedure Redirect(e, before, after: IInterface; var hits: integer);
var i: integer;
    target: IInterface;
begin
  if ElementCount(e) > 0 then begin
    for i := 0 to ElementCount(e) - 1 do
      Redirect(ElementByIndex(e, i), before, after, hits);
    Exit;
  end;
  if Name(e) <> 'FormID' then Exit;
  target := LinksTo(e);
  Require(Assigned(target), 'unresolved fade');
  Require(GetLoadOrderFormID(target) = GetLoadOrderFormID(before), 'unexpected fade');
  SetEditValue(e, IntToHex(GetLoadOrderFormID(after), 8));
  Require(GetLoadOrderFormID(LinksTo(e)) = GetLoadOrderFormID(after), 'fade readback failed');
  Inc(hits);
end;

procedure NightPerson(plugin: string; id: integer);
var src, rec, scripts, scriptEntry, props, prop: IInterface;
    i, j, intro, outro: integer;
    propName: string;
begin
  src := Winner(plugin, 'MGEF', id);
  report.Add('MGEF ' + IntToHex(id, 6) + ' from ' + GetFileName(GetFile(src)));
  rec := CopyWinner(src, False);
  scripts := AtPath(rec, 'VMAD\Scripts');
  intro := 0;
  outro := 0;
  for i := 0 to ElementCount(scripts) - 1 do begin
    scriptEntry := ElementByIndex(scripts, i);
    if SameText(GetElementEditValues(scriptEntry, 'ScriptName'), 'PerkNightPersonEffectScript') then begin
      props := AtPath(scriptEntry, 'Properties');
      for j := 0 to ElementCount(props) - 1 do begin
        prop := ElementByIndex(props, j);
        propName := GetElementEditValues(prop, 'propertyName');
        if propName = 'IntroFX' then Redirect(prop, oldOn, newOn, intro);
        if propName = 'OutroFX' then Redirect(prop, oldOff, newOff, outro);
      end;
    end;
  end;
  Require((intro = 1) and (outro = 1), 'expected one link per fade');
end;

procedure Build;
var i, cleared: integer;
    line, op: string;
    rec: IInterface;
    stream: TFileStream;
begin
  plan.LoadFromFile(ScriptsPath + 'night-plan.tsv');
  Require(Col(plan[0], 0) = 'preset', 'missing preset');
  report.Add(plan[0]);
  Require(plan[plan.Count - 1] = 'end' + #9 + '41', 'incomplete plan');
  Require(not FileExists(ScriptsPath + OutputName), 'use a fresh scripts folder');
  for i := 0 to FileCount - 1 do
    Require(not SameText(GetFileName(FileByIndex(i)), OutputName), 'output already loaded');
  patch := AddNewFileName(OutputName, True);
  Require(Assigned(patch), 'could not create patch');
  { Game 1.10.163 accepts only 800..FFF for new forms in a light plugin; xEdit starts at 1. }
  SetElementNativeValues(ElementByIndex(patch, 0), 'HEDR\Next Object ID', $800);
  cleared := 6;
  for i := 1 to plan.Count - 2 do begin
    line := plan[i];
    op := Col(line, 0);
    if op = 'record' then begin
      Require(cleared = 6, 'missing blur edits');
      rec := Filter(line);
      cleared := 0;
    end else if op = 'zero' then begin
      ClearCurve(rec, line);
      Inc(cleared);
    end else if op = 'set' then Tune(rec, line)
    else Require(False, 'unknown operation');
  end;
  Require((cleared = 6) and (seen.Count = 41), 'incomplete filters');
  Require(Assigned(newOn) and Assigned(newOff), 'missing Night Person copies');
  NightPerson('Fallout4.esm', $1E07A0);
  NightPerson('DLCCoast.esm', $05D118);
  CheckMasters(patch);
  CleanMasters(patch);
  stream := TFileStream.Create(ScriptsPath + OutputName, fmCreate);
  try
    FileWriteToStream(patch, stream, False);
  finally
    stream.Free;
  end;
  report.Add('RESULT: OK');
end;

function Initialize: integer;
begin
  Result := 1;
  report := TStringList.Create;
  plan := TStringList.Create;
  seen := TStringList.Create;
  try
    try
      Build;
    except
      on E: Exception do begin
        report.Add('FAIL: ' + E.Message);
        if Assigned(patch) then DiscardFile(patch);
      end;
    end;
  finally
    report.Add('DONE');
    report.SaveToFile(ScriptsPath + 'report.txt');
    seen.Free;
    plan.Free;
    report.Free;
  end;
end;

end.
