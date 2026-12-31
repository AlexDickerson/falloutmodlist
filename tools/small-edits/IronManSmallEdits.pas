unit IronManSmallEdits;

const
  OutputFileName = 'IronManSmallEdits.esp';
  BaseName = 'Fallout4.esm';

var
  baseFile, dest: IInterface;
  plan, audit: TStringList;
  enabledCount: integer;

procedure Require(ok: boolean; reason: string);
begin
  if not ok then raise Exception.Create(reason);
end;

function Take(var line: string; separator: string): string;
var p: integer;
begin
  p := Pos(separator, line);
  Require(p > 1, 'missing value in ' + line);
  Result := Copy(line, 1, p-1);
  Delete(line, 1, p);
end;

function Loaded(filename: string): boolean;
var i: integer;
begin
  Result := True;
  for i := 0 to FileCount-1 do
    if SameText(GetFileName(FileByIndex(i)), filename) then Exit;
  Result := False;
end;

function Setting(row: integer; key, oldFile: string): string;
var line, flag: string;
begin
  line := plan[row];
  Require(Take(line, #9) = key, 'expected ' + key);
  flag := Take(line, #9);
  Require((flag = '0') or (flag = '1'), 'invalid switch ' + key);
  Require((line <> '') and (Pos(#9, line) = 0), 'invalid settings ' + key);
  audit.Add(plan[row]);
  Result := '';
  if flag = '0' then Exit;
  Require(not Loaded(oldFile), 'remove from build inputs: ' + oldFile);
  Inc(enabledCount);
  Result := line;
end;

function Field(e: IInterface; path: string): IInterface;
begin
  Result := ElementByPath(e, path);
  Require(Assigned(Result), 'missing ' + path);
end;

procedure Number(e: IInterface; path: string; value: integer);
var f: IInterface;
begin
  f := Field(e, path);
  SetNativeValue(f, value);
  Require(GetNativeValue(f) = value, 'write failed: ' + path);
end;

function Original(id: integer; sig: string): IInterface;
begin
  Result := RecordByFormID(baseFile, id, False);
  Require(Assigned(Result), 'missing ' + IntToHex(id, 8));
  Require(Signature(Result) = sig, 'expected ' + sig);
end;

function Winner(id: integer; sig: string): IInterface;
begin
  Result := WinningOverride(Original(id, sig));
  Require(Assigned(Result), 'no winner');
  Require(not GetIsDeleted(Result), 'deleted ' + Name(Result));
  Require(SameText(GetFileName(GetFile(Result)), BaseName),
    're-audit changed winner: ' + Name(Result));
end;

function OverrideRecord(id: integer; sig: string): IInterface;
var source: IInterface;
begin
  source := Winner(id, sig);
  audit.Add('Override ' + sig + ' ' + IntToHex(id, 8));
  Result := wbCopyElementToFile(source, dest, False, True);
  Require(Assigned(Result), 'override failed');
  Require(not IsMaster(Result), 'unexpected new record');
  Require(GetFileName(GetFile(Result)) = OutputFileName, 'wrong destination');
end;

{ Append to a condition array. All comparisons here use numeric equality.
  Bit zero continues the OR group. Form parameters are Fallout4-local. }
procedure Predicate(owner: IInterface; fn, arg, expected: integer; useOr, player: boolean);
var conditions, item, data: IInterface;
    n: integer;
begin
  n := 0;
  conditions := ElementByPath(owner, 'Conditions');
  if not Assigned(conditions) then
    conditions := Add(owner, 'Conditions', True)
  else n := ElementCount(conditions);
  Require(Assigned(conditions), 'cannot create Conditions');
  if ElementCount(conditions) > n then
    item := ElementByIndex(conditions, n)
  else
    item := ElementAssign(conditions, HighInteger, nil, False);
  Require(ElementCount(conditions) = n+1, 'condition append failed');
  data := Field(item, 'CTDA');
  Number(data, 'Function', fn);
  if useOr then Number(data, 'Type', 1)
  else Number(data, 'Type', 0);
  Number(data, 'Comparison Value', expected);
  if (arg <> 0) or (fn = 325) then Number(data, 'Parameter #1', arg);
  if player then begin
    Number(data, 'Run On', 2);
    Number(data, 'Reference', $14);
  end else Number(data, 'Run On', 0);
end;

procedure Berry(settings: string);
var effect, spell, entry: IInterface;
begin
  Require(settings = 'weapon-drawn', 'unknown Berry policy');
  effect := OverrideRecord($2486F7, 'MGEF');
  Require(ElementCount(Field(effect, 'Conditions')) = 1, 'changed cloak');
  Predicate(effect, 263, 0, 1, False, True);
  Predicate(effect, 779, 0, 0, False, True);
  spell := OverrideRecord($2486F8, 'SPEL');
  Require(ElementCount(Field(spell, 'Effects')) = 1, 'changed effect count');
  entry := ElementByIndex(Field(spell, 'Effects'), 0);
  Require(GetNativeValue(Field(entry, 'EFID')) = $2486F7, 'changed effect');
  Require(ElementCount(Field(entry, 'Conditions')) = 1, 'changed spell');
  Predicate(entry, 71, $23C01, 0, False, False);
end;

procedure Molotov(settings: string);
var blast: IInterface;
    force, damage: integer;
begin
  force := StrToInt(Take(settings, ','));
  damage := StrToInt(settings);
  Require((force > 0) and (force < 5) and (damage > 0) and (damage < 50), 'invalid blast');
  blast := OverrideRecord($1D412E, 'EXPL');
  Number(blast, 'DATA\Force', force);
  Number(blast, 'DATA\Damage', damage);
  Number(blast, 'DATA\Stagger', 0);
end;

procedure Midnight(settings: string);
var pkg, branch: IInterface;
begin
  Require(settings = 'protect-unique', 'unknown workshop policy');
  pkg := OverrideRecord($7265C, 'PACK');
  branch := ElementByIndex(Field(pkg, 'Procedure Tree\Branches'), 6);
  Require(GetElementEditValues(branch, 'PNAM') = 'Travel', 'expected Travel');
  Require(GetNativeValue(Field(branch, 'CITC')) = 0, 'Travel already conditional');
  { Allow travel if unique, unlinked, in scene/dialogue, or outside location. }
  Predicate(branch, 641, 0, 1, True, False);
  Predicate(branch, 362, $54BA6, 0, True, False);
  Predicate(branch, 590, 0, 1, True, False);
  Predicate(branch, 249, 0, 1, True, False);
  Predicate(branch, 325, 0, 0, False, False);
  Number(branch, 'CITC', 5);
  Require(ElementCount(Field(branch, 'Conditions')) = 5, 'Travel condition count');
end;

procedure Laser(settings: string);
var donor, node: IInterface;
    model: string;
    i: integer;
begin
  donor := Winner(StrToInt('$' + settings), 'ADDN');
  model := GetEditValue(Field(donor, 'Model\MODL'));
  Require(model <> '', 'empty particle model');
  for i := 0 to 1 do begin
    if i = 0 then node := OverrideRecord($0A029A, 'ADDN')
    else node := OverrideRecord($126024, 'ADDN');
    SetEditValue(Field(node, 'Model\MODL'), model);
    Require(GetElementEditValues(node, 'Model\MODL') = model, 'model write failed');
  end;
end;

procedure RangeInput(pkg: IInterface; slot, key, distance: integer);
var indexEntry, input: IInterface;
begin
  indexEntry := ElementByIndex(Field(pkg, 'Package Data\Data Inputs'), slot);
  Require(GetNativeValue(Field(indexEntry, 'UNAM')) = key, 'changed range key');
  input := ElementByIndex(Field(pkg, 'Package Data\Data Input Values'), slot);
  Require(GetElementEditValues(input, 'ANAM') = 'Float', 'expected float');
  Require(distance < 0, 'expected negative range');
  Number(input, 'CNAM', distance);
end;

procedure Dogmeat(settings: string);
var pkg: IInterface;
    i, nearKey, farKey, first, last: integer;
begin
  pkg := OverrideRecord($604C5, 'PACK');
  Require(GetNativeValue(Field(pkg, 'PKCU\Package Template')) = $604C6, 'changed template');
  settings := settings + ',';
  for i := 0 to 2 do begin
    case i of
      0: begin nearKey := 1; farKey := 5; end;
      1: begin nearKey := 35; farKey := 37; end;
      2: begin nearKey := 41; farKey := 43; end;
    end;
    first := StrToInt(Take(settings, ','));
    last := StrToInt(Take(settings, ','));
    Require(last < first, 'invalid range order');
    RangeInput(pkg, 3+i*4, nearKey, first);
    RangeInput(pkg, 5+i*4, farKey, last);
  end;
  Require(settings = '', 'extra range');
end;

procedure NotifyInstead(id, seconds: integer);
var flags: integer;
    msg: IInterface;
begin
  msg := OverrideRecord(id, 'MESG');
  flags := GetNativeValue(Field(msg, 'DNAM'));
  Number(msg, 'DNAM', flags and (not 1));
  if not ElementExists(msg, 'TNAM') then Add(msg, 'TNAM', True);
  Number(msg, 'TNAM', seconds);
end;

procedure Tutorial(settings: string);
var i, seconds: integer;
begin
  seconds := StrToInt(settings);
  Require((seconds > 0) and (seconds <= 10), 'invalid notification time');
  for i := $523AF to $523B7 do
    if i <> $523B2 then NotifyInstead(i, seconds);
  NotifyInstead($19FFB9, seconds);
end;

function StackSteam(id: integer): boolean;
begin
  Result := ((id >= $36180) and (id <= $36184)) or (id = $36B3D);
end;

procedure Industrial(settings: string);
var cell, tempGroup, ref, edited: IInterface;
    row: string;
    i, expected, found, total, id: integer;
begin
  total := 0;
  settings := settings + ',';
  while settings <> '' do begin
    row := Take(settings, ',');
    id := StrToInt('$' + Take(row, '='));
    expected := StrToInt(row);
    cell := Original(id, 'CELL');
    Require(SameText(GetFileName(GetFile(WinningOverride(cell))), 'prp.esp'),
      'expected PRP cell winner ' + Name(cell));
    tempGroup := FindChildGroup(ChildGroup(cell), 9, cell);
    Require(Assigned(tempGroup), 'no temporary references');
    found := 0;
    for i := 0 to ElementCount(tempGroup)-1 do begin
      ref := ElementByIndex(tempGroup, i);
      if Signature(ref) = 'REFR' then
        if StackSteam(GetNativeValue(Field(ref, 'NAME'))) then begin
          Require(not ElementExists(ref, 'XESP'), 'existing enable parent');
          Require(not GetIsInitiallyDisabled(ref), 'already disabled');
          edited := OverrideRecord(FormID(ref), 'REFR');
          SetIsInitiallyDisabled(edited, True);
          Require(GetIsInitiallyDisabled(edited), 'flag failed');
          Inc(found);
        end;
    end;
    Require(found = expected, 're-audit stack count ' + Name(cell));
    total := total + found;
  end;
  Require(total = 36, 'expected 36 stacks');
end;

procedure Build;
var settings: string;
    output: TFileStream;
begin
  plan.LoadFromFile(ScriptsPath + 'edits.tsv');
  Require(plan.Count = 9, 'expected eight switches');
  Require(plan[0] = 'feature' + #9 + 'enabled' + #9 + 'settings', 'wrong table');
  Require(not FileExists(ScriptsPath + OutputFileName), 'output exists');
  Require(not Loaded(OutputFileName), 'patch already loaded');
  baseFile := FileByIndex(0);
  Require(SameText(GetFileName(baseFile), BaseName), 'missing base game');
  Require(Loaded('prp.esp'), 'load the full list with PRP');
  enabledCount := 0;
  settings := Setting(8, 'dialogue', 'NoDialogueAutoRotAndForcedPos.esp');
  Require(settings = '', 'dialogue requires a script');
  dest := AddNewFileName(OutputFileName, True);
  Require(Assigned(dest), 'cannot create light plugin');
  AddMasterIfMissing(dest, BaseName);
  settings := Setting(1, 'berry', 'Less Annoying Berry Mentats.esp');
  if settings <> '' then Berry(settings);
  settings := Setting(2, 'molotov', 'dcc-molotov-nerf.esp');
  if settings <> '' then Molotov(settings);
  settings := Setting(3, 'midnight', 'MidnightCultFix.esp');
  if settings <> '' then Midnight(settings);
  settings := Setting(4, 'laser', 'CROSS_ReducedLaserSmoke.esp');
  if settings <> '' then Laser(settings);
  settings := Setting(5, 'industrial', 'No Industrial Smoke v1.0.esp');
  if settings <> '' then Industrial(settings);
  settings := Setting(6, 'dogmeat', 'Dogmeat Follow Behind.esp');
  if settings <> '' then Dogmeat(settings);
  settings := Setting(7, 'tutorial', 'Less intrusive tutorial.esp');
  if settings <> '' then Tutorial(settings);
  Require(enabledCount > 0, 'nothing enabled');
  CleanMasters(dest);
  Require(MasterCount(dest) = 1, 'unexpected masters');
  Require(SameText(GetFileName(MasterByIndex(dest, 0)), BaseName), 'wrong master');
  output := TFileStream.Create(ScriptsPath + OutputFileName, fmCreate);
  try
    FileWriteToStream(dest, output, False);
  finally
    output.Free;
  end;
  audit.Add('RESULT: OK');
end;

function Initialize: integer;
begin
  Result := 1;
  audit := TStringList.Create;
  plan := TStringList.Create;
  try
    try
      Build;
    except
      on E: Exception do begin
        audit.Add('FAIL: ' + E.Message);
        if Assigned(dest) then DiscardFile(dest);
      end;
    end;
    audit.Add('DONE');
    audit.SaveToFile(ScriptsPath + 'report.txt');
  finally
    plan.Free;
    audit.Free;
  end;
end;

end.
