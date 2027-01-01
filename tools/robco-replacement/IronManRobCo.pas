unit IronManRobCo;

uses ClaudeMasters;

const
  OutputName = 'IronManRobCo.esp';
  ReloadFile = 'TacticalReload.esm';

var
  report, rows, order: TStringList;
  patch, reloadKey, glasses: IInterface;

procedure Require(ok: Boolean; msg: string);
begin
  if not ok then raise Exception.Create(msg);
end;

function Field(line: string; idx: integer): string;
var i, p: integer;
begin
  for i := 1 to idx do begin
    p := Pos(#9, line);
    Require(p > 0, 'missing column');
    Delete(line, 1, p);
  end;
  Result := Copy(line, 1, Pos(#9, line + #9) - 1);
end;

procedure CheckOrder;
var i, n: integer;
    filename: string;
begin
  Require(not FileExists(ScriptsPath + OutputName), 'stale output');
  order.LoadFromFile(ScriptsPath + 'robco-order.txt');
  Require(order.Count > 8, 'short order');
  Require(StrToInt(order[0]) = order.Count - 1, 'order count');
  order.Delete(0);
  n := 0;
  for i := 0 to FileCount - 1 do begin
    filename := GetFileName(FileByIndex(i));
    Require(not SameText(filename, OutputName), 'output already loaded');
    if not SameText(filename, 'Fallout4.exe') then begin
      Require(n < order.Count, 'extra file ' + filename);
      Require(SameText(filename, order[n]), 'expected ' + order[n] + ', found ' + filename);
      Inc(n);
    end;
  end;
  Require(n = order.Count, 'partial load');
  Require(order.IndexOf('GameBalance.esp') >= 0, 'missing GameBalance');
  Require(order.IndexOf('Enhanced Vanilla Armor and Clothing.esp') >= 0, 'missing EVAC');
end;

function Winner(line: string): IInterface;
var i, j, id: integer;
    plugin, sig: string;
    grp, rec: IInterface;
begin
  Result := nil;
  sig := Field(line, 0);
  plugin := Field(line, 1);
  id := StrToInt('$' + Field(line, 2));
  for i := 0 to FileCount - 1 do
    if SameText(GetFileName(FileByIndex(i)), plugin) then begin
      grp := GroupBySignature(FileByIndex(i), sig);
      Require(Assigned(grp), 'missing group ' + sig);
      for j := 0 to ElementCount(grp) - 1 do begin
        rec := ElementByIndex(grp, j);
        if IsMaster(rec) and ((FormID(rec) and $FFFFFF) = id) then begin
          Result := WinningOverride(rec);
          Require(Assigned(Result), 'missing winner');
          Require(not GetIsDeleted(Result), 'deleted winner');
          Require(Signature(Result) = sig, 'signature changed');
          Require(SameText(GetFileName(GetFile(Result)), Field(line, 4)), 'winner changed');
          if sig <> 'LVLI' then Require(EditorID(Result) = Field(line, 3), 'editor ID changed');
          Exit;
        end;
      end;
    end;
  Require(False, 'missing record ' + plugin + ' ' + Field(line, 2));
end;

function RequiredField(rec: IInterface; path: string): IInterface;
begin
  Result := ElementByPath(rec, path);
  Require(Assigned(Result), 'missing ' + path);
end;

function Flags(rec: IInterface): IInterface;
begin
  Result := RequiredField(rec, 'BOD2\First Person Flags');
end;

function KeyID(rec: IInterface): string;
begin
  Require(Assigned(rec), 'unresolved keyword');
  Require(Signature(rec) = 'KYWD', 'invalid keyword');
  Result := IntToHex(GetLoadOrderFormID(rec), 8);
end;

{ KWDA may be sorted. Compare the multiset of resolved links. }
procedure ReadKeys(rec: IInterface; count: integer; keys: TStringList);
var kw: IInterface;
    i: integer;
begin
  kw := RequiredField(rec, 'KWDA');
  Require(GetNativeValue(RequiredField(rec, 'KSIZ')) = count, 'KSIZ changed');
  Require(ElementCount(kw) = count, 'keyword count changed');
  for i := 0 to count - 1 do
    keys.Add(KeyID(LinksTo(ElementByIndex(kw, i))));
end;

function Entries(rec: IInterface): IInterface;
begin
  if Signature(rec) = 'FLST' then Result := RequiredField(rec, 'FormIDs')
  else Result := RequiredField(rec, 'Leveled List Entries');
end;

function ListLink(entry: IInterface; leveled: Boolean): IInterface;
begin
  if leveled then Result := RequiredField(entry, 'LVLO\Reference')
  else Result := entry;
end;

procedure VerifyList(rec: IInterface; expected: integer);
var items, entry, target: IInterface;
    leveled: Boolean;
    i, hits, n: integer;
begin
  leveled := Signature(rec) = 'LVLI';
  items := Entries(rec);
  n := ElementCount(items);
  if leveled then begin
    Require(GetNativeValue(RequiredField(rec, 'LLCT')) = n, 'list count mismatch');
    Require((n > 0) and (n < 255 + expected), 'empty or full list');
  end else Require(n = 9 + expected, 'unexpected scrap count');
  hits := 0;
  for i := 0 to n - 1 do begin
    entry := ElementByIndex(items, i);
    target := LinksTo(ListLink(entry, leveled));
    Require(Assigned(target), 'unresolved list link');
    if GetLoadOrderFormID(target) = GetLoadOrderFormID(glasses) then begin
      Inc(hits);
      if leveled then begin
        Require(GetElementNativeValues(entry, 'LVLO\Level') = 1, 'bad level');
        Require(GetElementNativeValues(entry, 'LVLO\Count') = 1, 'bad count');
        Require(GetElementNativeValues(entry, 'LVLO\Chance None') = 0, 'bad chance');
      end;
    end;
  end;
  Require(hits = expected, 'unexpected glasses membership');
end;

procedure AppendGlasses(src, dest: IInterface);
var entry: IInterface;
    n: integer;
    leveled: Boolean;
begin
  n := ElementCount(Entries(src));
  leveled := Signature(dest) = 'LVLI';
  entry := ElementAssign(Entries(dest), HighInteger, nil, False);
  Require(Assigned(entry), 'list append failed');
  if leveled then begin
    SetElementNativeValues(entry, 'LVLO\Level', 1);
    SetElementNativeValues(entry, 'LVLO\Count', 1);
    SetElementNativeValues(entry, 'LVLO\Chance None', 0);
    SetElementNativeValues(dest, 'LLCT', n + 1);
  end;
  SetEditValue(ListLink(entry, leveled), IntToHex(GetLoadOrderFormID(glasses), 8));
  Require(ElementCount(Entries(dest)) = n + 1, 'list size changed');
  VerifyList(dest, 1);
end;



procedure CheckPosition(line: string; nameCol, positionCol: integer);
var posn: integer;
begin
  { Count from one in the ordered plugin list, including official masters. }
  posn := StrToInt(Field(line, positionCol));
  Require((posn >= 1) and (posn <= order.Count), 'position out of range');
  Require(SameText(order[posn - 1], Field(line, nameCol)), 'plugin position changed');
end;

procedure ExpectRow(idx: integer; sig, plugin, id, winner, before, after: string);
var line: string;
    src: IInterface;
    keys: TStringList;
begin
  line := rows[idx];
  report.Add('Checking ' + plugin + ' ' + id);
  Require(line = sig + #9 + plugin + #9 + id + #9 + Field(line, 3) + #9 +
    winner + #9 + before + #9 + after + #9 + Field(line, 7) + #9 + Field(line, 8),
    'unexpected plan row');
  CheckPosition(line, 1, 7);
  CheckPosition(line, 4, 8);
  src := Winner(line);
  if idx = 8 then begin
    Require(EditorID(src) = 'ClothesHornRimmedGlasses', 'wrong glasses');
    glasses := src;
  end else if idx > 8 then VerifyList(src, 0)
  else if sig = 'KYWD' then begin
    Require(EditorID(src) = 'AnimsReloadReserve', 'wrong reload keyword');
    reloadKey := src;
  end else if sig = 'ARMO' then
    Require(GetNativeValue(Flags(src)) = StrToInt('$' + before), 'old mask changed')
  else begin
    keys := TStringList.Create;
    try
      ReadKeys(src, StrToInt(before), keys);
      Require(keys.IndexOf(KeyID(reloadKey)) < 0, 'keyword already present');
    finally
      keys.Free;
    end;
  end;
end;

procedure Preflight;
begin
  CheckOrder;
  rows.LoadFromFile(ScriptsPath + 'targets.tsv');
  Require(rows.Count = 16, 'wrong table length');
  { Pin the approved scope independently of the supplied table. }
  ExpectRow(1, 'KYWD', ReloadFile, '001734', 'MWAN94.esp', 'link', 'only');
  ExpectRow(2, 'ARMO', 'Fallout4.esm', '0B2D8F', 'IronManArmorTiers.esp', '001FF83F', '001FF83B');
  ExpectRow(3, 'ARMO', 'Fallout4.esm', '0DDB81', 'IronManArmorTiers.esp', '001FF83F', '001FF83B');
  ExpectRow(4, 'ARMO', 'Fallout4.esm', '115AEB', 'Unofficial Fallout 4 Patch.esp', '0007FFFB', '0001FFFB');
  ExpectRow(5, 'ARMO', 'DLCCoast.esm', '04FA89', 'IronManArmorTiers.esp', '001F0003', '00010003');
  ExpectRow(6, 'WEAP', 'F2000.esp', '000FF1', 'WeaponBalance.esp', '8', '9');
  ExpectRow(7, 'WEAP', 'MP443.esp', '000F9B', 'WeaponBalance.esp', '9', '10');
  ExpectRow(8, 'ARMO', 'Enhanced Vanilla Armor and Clothing.esp', '000001', 'Enhanced Vanilla Armor and Clothing.esp', 'link', 'only');
  ExpectRow(9, 'LVLI', 'Fallout4.esm', '067390', 'Fallout4.esm', 'absent', '1x1x0');
  ExpectRow(10, 'LVLI', 'Fallout4.esm', '11A36E', 'Fallout4.esm', 'absent', '1x1x0');
  ExpectRow(11, 'LVLI', 'Fallout4.esm', '11A36F', 'Fallout4.esm', 'absent', '1x1x0');
  ExpectRow(12, 'LVLI', 'Fallout4.esm', '075931', 'Fallout4.esm', 'absent', '1x1x0');
  ExpectRow(13, 'LVLI', 'Fallout4.esm', '0D6E6A', 'Fallout4.esm', 'absent', '1x1x0');
  ExpectRow(14, 'LVLI', 'Fallout4.esm', '19DE9D', 'Fallout4.esm', 'absent', '1x1x0');
  ExpectRow(15, 'FLST', 'Fallout4.esm', '1F613D', 'Unofficial Fallout 4 Patch.esp', '9', '10');
end;

procedure AppendReload(src, dest: IInterface; line: string);
var expected, actual: TStringList;
    entry: IInterface;
    i: integer;
begin
  expected := TStringList.Create;
  actual := TStringList.Create;
  try
    ReadKeys(src, StrToInt(Field(line, 5)), expected);
    expected.Add(KeyID(reloadKey));
    entry := ElementAssign(RequiredField(dest, 'KWDA'), HighInteger, nil, False);
    Require(Assigned(entry), 'cannot append keyword');
    SetEditValue(entry, KeyID(reloadKey));
    SetNativeValue(RequiredField(dest, 'KSIZ'), expected.Count);
    ReadKeys(dest, StrToInt(Field(line, 6)), actual);
    expected.Sort;
    actual.Sort;
    for i := 0 to expected.Count - 1 do
      Require(expected[i] = actual[i], 'keyword readback failed');
  finally
    actual.Free;
    expected.Free;
  end;
end;

procedure OverrideOne(line: string);
var src, dest: IInterface;
    mask: integer;
begin
  src := Winner(line);
  AllowMaster(Field(line, 1));
  AllowMaster(GetFileName(GetFile(src)));
  AllowMastersOf(GetFile(src));
  SafeAddMasters(src, patch, False);
  dest := wbCopyElementToFile(src, patch, False, True);
  Require(Assigned(dest), 'copy failed');
  Require(not IsMaster(dest), 'unexpected new record');
  Require(GetLoadOrderFormID(dest) = GetLoadOrderFormID(src), 'wrong override');
  Require(EditorID(dest) = EditorID(src), 'editor ID changed on copy');
  if Signature(dest) = 'ARMO' then begin
    mask := StrToInt('$' + Field(line, 6));
    SetNativeValue(Flags(dest), mask);
    Require(GetNativeValue(Flags(dest)) = mask, 'mask readback failed');
  end else if Signature(dest) = 'WEAP' then AppendReload(src, dest, line)
  else AppendGlasses(src, dest);
  report.Add('Verified ' + EditorID(dest));
end;

procedure RequireMaster(plugin: string);
var i: integer;
begin
  for i := 0 to MasterCount(patch) - 1 do
    if SameText(GetFileName(MasterByIndex(patch, i)), plugin) then Exit;
  Require(False, 'missing output master ' + plugin);
end;

procedure Build;
var i: integer;
    stream: TFileStream;
begin
  Preflight;
  patch := AddNewFileName(OutputName, True);
  Require(Assigned(patch), 'cannot create light patch');
  SetElementNativeValues(ElementByIndex(patch, 0), 'HEDR\Next Object ID', $800);
  AllowMaster(ReloadFile);
  AddMasterIfMissing(patch, ReloadFile);
  for i := 2 to 7 do OverrideOne(rows[i]);
  AllowMaster(Field(rows[8], 1));
  AddMasterIfMissing(patch, Field(rows[8], 1));
  for i := 9 to 15 do OverrideOne(rows[i]);
  CheckMasters(patch);
  CleanMasters(patch);
  RequireMaster(ReloadFile);
  for i := 2 to 15 do RequireMaster(Field(rows[i], 1));
  CheckMasters(patch);
  Require(ElementCount(GroupBySignature(patch, 'ARMO')) = 4, 'armor count');
  Require(ElementCount(GroupBySignature(patch, 'WEAP')) = 2, 'weapon count');
  Require(ElementCount(GroupBySignature(patch, 'LVLI')) = 6, 'leveled count');
  Require(ElementCount(GroupBySignature(patch, 'FLST')) = 1, 'form list count');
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
  rows := TStringList.Create;
  order := TStringList.Create;
  try
    try
      Build;
    except
      on E: Exception do begin
        report.Add('FAIL: ' + E.Message);
        { Never save the disposable session on failure. }
      end;
    end;
  finally
    report.Add('DONE');
    report.SaveToFile(ScriptsPath + 'report.txt');
    order.Free;
    rows.Free;
    report.Free;
  end;
end;

end.
