unit IronManDLCOff;

uses ClaudeMasters;

const
  OutputName = 'IronManDLCOff.esp';
  HeaderFlags = 'Record Header\Record Flags';

var
  plan, report, seen, parents: TStringList;
  patch: IInterface;

procedure Require(ok: Boolean; msg: string);
begin
  if not ok then raise Exception.Create(msg);
end;

function FieldAt(line: string; idx: integer): string;
var i, p: integer;
begin
  for i := 1 to idx do begin
    p := Pos(#9, line);
    Require(p > 0, 'short row');
    Delete(line, 1, p);
  end;
  Result := Copy(line, 1, Pos(#9, line + #9) - 1);
end;

function Needed(rec: IInterface; path: string): IInterface;
begin
  Result := ElementByPath(rec, path);
  Require(Assigned(Result), 'missing ' + path);
end;

function Loaded(filename: string): IInterface;
var i: integer;
begin
  Result := nil;
  for i := 0 to FileCount - 1 do
    if SameText(GetFileName(FileByIndex(i)), filename) then begin
      Result := FileByIndex(i);
      Exit;
    end;
end;

function SourceRecord(line: string): IInterface;
var owner, base: IInterface;
    localID: integer;
    ed: string;
begin
  owner := Loaded(FieldAt(line, 0));
  Require(Assigned(owner), 'missing owner');
  localID := StrToInt('$' + FieldAt(line, 1));
  base := RecordByFormID(owner, (MasterCount(owner) shl 24) or localID, False);
  Require(Assigned(base), 'missing form');
  Require(IsMaster(base) and ((FixedFormID(base) and $FFFFFF) = localID), 'wrong origin');
  Result := WinningOverride(base);
  Require(Assigned(Result), 'missing winner');
  Require(not GetIsDeleted(Result), 'deleted winner');
  ed := FieldAt(line, 3);
  if ed = '-' then ed := '';
  Require((Signature(Result) = FieldAt(line, 2)) and (EditorID(Result) = ed), 'identity changed');
  Require(SameText(GetFileName(GetFile(Result)), FieldAt(line, 5)), 'winner changed');
end;

procedure AppendFalse(container: IInterface);
var arr, entry, data: IInterface;
    n: integer;
begin
  arr := ElementByPath(container, 'Conditions');
  n := 0;
  if Assigned(arr) then n := ElementCount(arr)
  else arr := Add(container, 'Conditions', True);
  Require(Assigned(arr), 'no condition array');
  { Add can create the first empty entry itself. }
  if ElementCount(arr) = n then ElementAssign(arr, HighInteger, nil, False);
  Require(ElementCount(arr) = n+1, 'condition append failed');
  entry := ElementByIndex(arr, n);
  data := Needed(entry, 'CTDA');
  SetElementNativeValues(data, 'Type', 0);
  SetElementEditValues(data, 'Function', 'GetLevel');
  SetElementNativeValues(data, 'Comparison Value', -9999.0);
  Require((GetElementNativeValues(data, 'Type') = 0) and
          (GetElementEditValues(data, 'Function') = 'GetLevel') and
          (Abs(GetElementNativeValues(data, 'Comparison Value') + 9999.0) < 0.01), 'condition readback');
end;

procedure Block(container: IInterface);
var arr: IInterface;
    n: integer;
begin
  arr := ElementByPath(container, 'Conditions');
  if Assigned(arr) then begin
    n := ElementCount(arr);
    { A false operand closes a trailing OR group without changing its result. }
    if n > 0 then
      if (GetElementNativeValues(ElementByIndex(arr, n-1), 'CTDA\Type') and 1) <> 0 then
        AppendFalse(container);
  end;
  AppendFalse(container);
end;

procedure BlockBuildMessages(rec: IInterface);
var stages, stageRec, entries: IInterface;
    i, j, num, total, expected: integer;
begin
  stages := Needed(rec, 'Stages');
  total := 0;
  if EditorID(rec) = 'DLC05Init' then expected := 6
  else begin
    Require(EditorID(rec) = 'DLC02WorkshopAttackStarter', 'wrong workshop quest');
    expected := 3;
  end;
  for i := 0 to ElementCount(stages)-1 do begin
    stageRec := ElementByIndex(stages, i);
    num := GetNativeValue(Needed(stageRec, 'INDX\Stage Index'));
    if (num = 10) or (num = 20) or (num = 30) or
       ((expected = 6) and ((num = 100) or (num = 110) or (num = 120))) then begin
      entries := Needed(stageRec, 'Log Entries');
      Require(ElementCount(entries) > 0, 'empty stage');
      for j := 0 to ElementCount(entries)-1 do Block(ElementByIndex(entries, j));
      Inc(total);
    end;
  end;
  Require(total = expected, 'workshop stages changed');
end;

{ ChildrenOf on group 6 yields the cell, group 1 the world. Interior
  cells have no world group. Walk the source hierarchy, never the patch. }
function ParentOfKind(rec: IInterface; kind: integer): IInterface;
var grp: IInterface;
begin
  Result := nil;
  grp := GetContainer(rec);
  while Assigned(grp) do begin
    if ElementType(grp) <> etGroupRecord then Exit;
    if GroupType(grp) = kind then begin
      Result := ChildrenOf(grp);
      Require(Assigned(Result), 'unresolved parent');
      Exit;
    end;
    grp := GetContainer(grp);
  end;
end;

function PriorWinner(rec: IInterface): IInterface;
var base, candidate: IInterface;
    i: integer;
begin
  base := MasterOrSelf(rec);
  Require(not Equals(GetFile(base), patch), 'new parent record');
  Result := base;
  for i := 0 to OverrideCount(base)-1 do begin
    candidate := OverrideByIndex(base, i);
    if not Equals(GetFile(candidate), patch) then Result := candidate;
  end;
  Require(not GetIsDeleted(Result), 'deleted parent winner');
end;

procedure SeedParent(parent: IInterface; sig: string);
var src, dest: IInterface;
    key: string;
begin
  src := PriorWinner(parent);
  Require(Signature(src) = sig, 'unexpected parent type');
  key := sig + ' ' + IntToHex(GetLoadOrderFormID(src), 8);
  if parents.IndexOf(key) >= 0 then Exit;
  report.Add(key + ' from ' + GetFileName(GetFile(src)));
  AllowMaster(GetFileName(GetFile(src)));
  AllowMastersOf(GetFile(src));
  SafeAddMasters(src, patch, False);
  { Shallow override. Never copy the world or cell's children. }
  dest := wbCopyElementToFile(src, patch, False, False);
  Require(Assigned(dest), 'parent copy failed');
  Require(Equals(GetFile(dest), patch) and not IsMaster(dest) and
          (GetLoadOrderFormID(dest) = GetLoadOrderFormID(src)), 'wrong parent copy');
  { The copier can change compression on an otherwise identical cell. }
  if (GetElementNativeValues(dest, HeaderFlags) xor GetElementNativeValues(src, HeaderFlags)) = $40000 then
    SetElementNativeValues(dest, HeaderFlags, GetElementNativeValues(src, HeaderFlags));
  { A shallow copy creates a skeleton. Assign the record fields without child groups. }
  ElementAssign(dest, LowInteger, src, False);
  parents.Add(key);
end;

procedure SeedParents(src: IInterface);
var cellRec, worldRec: IInterface;
begin
  Require(Assigned(Loaded('prp.esp')), 'missing PRP for placed references');
  cellRec := ParentOfKind(src, 6);
  Require(Assigned(cellRec), 'placed reference without CELL');
  worldRec := ParentOfKind(cellRec, 1);
  if Assigned(worldRec) then SeedParent(worldRec, 'WRLD');
  SeedParent(cellRec, 'CELL');
end;

procedure CompareField(a, b: IInterface; key: string);
var i, n: integer;
    leftLink, rightLink: IInterface;
begin
  Require((ElementType(a) = ElementType(b)) and (DefType(a) = DefType(b)),
          key + ' field type changed');
  n := ElementCount(a);
  Require(n = ElementCount(b), key + ' field count changed');
  if n > 0 then begin
    for i := 0 to n-1 do
      CompareField(ElementByIndex(a, i), ElementByIndex(b, i), key);
    Exit;
  end;
  leftLink := LinksTo(a);
  rightLink := LinksTo(b);
  if Assigned(leftLink) or Assigned(rightLink) then begin
    Require(Assigned(leftLink) and Assigned(rightLink), key + ' missing link');
    Require(GetLoadOrderFormID(leftLink) = GetLoadOrderFormID(rightLink), key + ' link changed');
  end else
    Require((GetEditValue(a) = GetEditValue(b)) and (SortKey(a, False) = SortKey(b, False)),
            key + ' value changed');
end;

procedure CheckParents;
var i, j, checked: integer;
    rec, src, a, b: IInterface;
    sig, key: string;
begin
  checked := 0;
  for i := 0 to RecordCount(patch)-1 do begin
    rec := RecordByIndex(patch, i);
    sig := Signature(rec);
    if (sig = 'CELL') or (sig = 'WRLD') then begin
      key := sig + ' ' + IntToHex(GetLoadOrderFormID(rec), 8);
      Require(parents.IndexOf(key) >= 0, 'unexpected ' + key);
      src := PriorWinner(rec);
      Require((GetLoadOrderFormID(src) = GetLoadOrderFormID(rec)) and
              (GetFormVersion(src) = GetFormVersion(rec)) and
              (GetElementNativeValues(src, HeaderFlags) = GetElementNativeValues(rec, HeaderFlags)),
              key + ' header changed');
      { xEdit generates file-local offset and size tables during serialization.
        Require every other field in order, including ICON, MHDT and map data. }
      if ElementCount(src) <> ElementCount(rec) then
        Require(
              ((sig = 'WRLD') and (ElementCount(src) = ElementCount(rec)+2) and
               Equals(ElementByIndex(src, ElementCount(rec)), Needed(src, 'OFST')) and
               Equals(ElementByIndex(src, ElementCount(rec)+1), Needed(src, 'CLSZ')) and
               not Assigned(ElementByPath(rec, 'OFST')) and not Assigned(ElementByPath(rec, 'CLSZ'))), key + ' record shape changed');
      { Locate the header by identity. File-relative IDs and serialized
        sizes may change. Compare ordered payloads after master cleanup. }
      for j := 0 to ElementCount(rec)-1 do begin
        a := ElementByIndex(src, j);
        b := ElementByIndex(rec, j);
        if Equals(a, Needed(src, 'Record Header')) then begin
          Require(Equals(b, Needed(rec, 'Record Header')), key + ' misplaced header');
          Continue;
        end;
        Require(Path(a) = Path(b), key + ' field changed');
        CompareField(a, b, key + ' ' + Name(a));
      end;
      Inc(checked);
    end;
  end;
  Require(checked = parents.Count, 'parent inventory mismatch');
  report.Add('Verified parents: ' + IntToStr(checked));
end;

procedure PatchRow(line: string);
var src, dest, bits: IInterface;
    op, sig, key: string;
    flags: cardinal;
begin
  report.Add(line);
  src := SourceRecord(line);
  key := IntToHex(GetLoadOrderFormID(src), 8);
  Require(seen.IndexOf(key) < 0, 'duplicate target');
  seen.Add(key);
  op := FieldAt(line, 4);
  sig := Signature(src);
  if sig = 'REFR' then SeedParents(src);
  AllowMaster(GetFileName(GetFile(src)));
  AllowMastersOf(GetFile(src));
  SafeAddMasters(src, patch, False);
  dest := wbCopyElementToFile(src, patch, False, True);
  Require(Assigned(dest), 'copy failed');
  Require(not IsMaster(dest) and (GetLoadOrderFormID(dest) = GetLoadOrderFormID(src))
          and SameText(GetFileName(GetFile(dest)), OutputName), 'wrong destination');
  if (op = 'startup') and (sig = 'QUST') then begin
    bits := Needed(dest, 'DNAM\Flags');
    flags := GetNativeValue(bits);
    Require((flags and 1) = 1, 'not start game enabled');
    flags := flags and $FFEE;
    SetNativeValue(bits, flags);
    Require(GetNativeValue(bits) = flags, 'quest flags readback');
  end else if (op = 'disable') and (sig = 'REFR') then begin
    Require(not Assigned(ElementByPath(dest, 'XESP')), 'enable parent');
    bits := Needed(dest, HeaderFlags);
    flags := GetNativeValue(bits);
    Require((flags and $800) = 0, 'already disabled');
    flags := flags or $800;
    SetNativeValue(bits, flags);
    Require(GetNativeValue(bits) = flags, 'reference flags readback');
  end else if (op = 'node') and (sig = 'SMQN') then begin
    Block(dest);
    Require(GetElementNativeValues(dest, 'CITC') = ElementCount(Needed(dest, 'Conditions')),
            'condition count mismatch');
  end else if (op = 'event') and (sig = 'QUST') then begin
    Require(Assigned(ElementByPath(dest, 'ENAM')), 'no story event');
    Block(Needed(dest, 'Story Manager Conditions'));
  end else if (op = 'stages') and (sig = 'QUST') then BlockBuildMessages(dest)
  else Require(False, 'unknown operation or signature');
end;

procedure Build;
var i: integer;
    stream: TFileStream;
begin
  Require(not Assigned(Loaded('DLC Timing.esp')), 'remove Timing in disposable inputs');
  Require(not Assigned(Loaded(OutputName)), 'output loaded');
  Require(not FileExists(ScriptsPath + OutputName), 'output exists');
  plan.LoadFromFile(ScriptsPath + 'dlc-plan.tsv');
  Require(plan.Count > 1, 'empty plan');
  Require(plan[plan.Count-1] = 'end' + #9 + IntToStr(plan.Count-1), 'incomplete plan');
  patch := AddNewFileName(OutputName, True);
  Require(Assigned(patch), 'create failed');
  Require((GetElementNativeValues(ElementByIndex(patch, 0), HeaderFlags) and $200) <> 0,
          'missing light flag');
  for i := 0 to plan.Count-2 do PatchRow(plan[i]);
  CheckMasters(patch);
  CleanMasters(patch);
  CheckParents;
  stream := TFileStream.Create(ScriptsPath + OutputName, fmCreate);
  try
    FileWriteToStream(patch, stream, False);
  finally
    stream.Free;
  end;
  report.Add('Overrides: ' + IntToStr(seen.Count));
  report.Add('RESULT: OK');
end;

function Initialize: integer;
begin
  Result := 1;
  plan := TStringList.Create;
  report := TStringList.Create;
  seen := TStringList.Create;
  parents := TStringList.Create;
  try
    try
      Build;
    except
      on E: Exception do begin
        report.Add('FAIL: ' + E.Message);
      end;
    end;
  finally
    report.Add('DONE');
    report.SaveToFile(ScriptsPath + 'report.txt');
    parents.Free;
    seen.Free;
    report.Free;
    plan.Free;
  end;
end;

end.
