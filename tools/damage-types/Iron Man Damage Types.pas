{
  Builds IronManDamageTypes.esp from targets.tsv, which lies next to this script.
  Each record is copied from its current winner, and only its damage type, resistance or rating changes.
  Any surprise stops the build, and no plugin is written.
}
unit IronManDamageTypes;

uses ClaudeMasters;

const
  OutputName = 'IronManDamageTypes.esp';

var
  report: TStringList;
  output: IInterface;

procedure Stop(text: string);
begin
  raise Exception.Create(text);
end;

function Field(line: string; index: integer): string;
var
  i, p: integer;
begin
  for i := 1 to index do begin
    p := Pos(#9, line);
    if p = 0 then line := '' else line := Copy(line, p + 1, Length(line));
  end;
  p := Pos(#9, line);
  if p > 0 then line := Copy(line, 1, p - 1);
  Result := line;
end;

function PluginByName(name: string): IInterface;
var
  i: integer;
begin
  Result := nil;
  for i := 0 to FileCount - 1 do
    if SameText(GetFileName(FileByIndex(i)), name) then begin
      Result := FileByIndex(i);
      Exit;
    end;
  Stop('plugin not loaded: ' + name);
end;

{ The record a plugin adds itself, by the last six digits of its ID. }
function OwnRecord(plugin, sig: string; id: integer): IInterface;
var
  group, e: IInterface;
  i: integer;
begin
  Result := nil;
  group := GroupBySignature(PluginByName(plugin), sig);
  for i := 0 to ElementCount(group) - 1 do begin
    e := ElementByIndex(group, i);
    if IsMaster(e) then
      if (FormID(e) and $FFFFFF) = id then begin
        Result := e;
        Exit;
      end;
  end;
  Stop('record not found: ' + plugin + ' ' + sig + ' ' + IntToHex(id, 6));
end;

procedure SetLink(e, target: IInterface);
begin
  SetEditValue(e, IntToHex(GetLoadOrderFormID(target), 8));
  if GetLoadOrderFormID(LinksTo(e)) <> GetLoadOrderFormID(target) then
    Stop('link not set: ' + FullPath(e));
end;

{ Points every link below e at another record. With a name, only links in fields of that name. }
function Relink(e, before, after: IInterface; fieldName: string): integer;
var
  i: integer;
  link: IInterface;
begin
  Result := 0;
  if ElementCount(e) > 0 then begin
    for i := ElementCount(e) - 1 downto 0 do
      Result := Result + Relink(ElementByIndex(e, i), before, after, fieldName);
    Exit;
  end;
  if (fieldName <> '') and (Name(e) <> fieldName) then Exit;
  link := LinksTo(e);
  if not Assigned(link) then Exit;
  if GetLoadOrderFormID(link) <> GetLoadOrderFormID(before) then Exit;
  SetLink(e, after);
  Result := 1;
end;

procedure AddRating(rec, damageType: IInterface; rating: integer);
var
  list, entry: IInterface;
begin
  list := ElementBySignature(rec, 'DAMA');
  if Assigned(list) then
    entry := ElementAssign(list, HighInteger, nil, False)
  else begin
    list := Add(rec, 'DAMA', True);
    entry := ElementByIndex(list, 0);
  end;
  { Newer xEdit versions also show a Curve Table field, which Fallout 4 records don't have. }
  if (Name(ElementByIndex(entry, 0)) <> 'Type') or (Name(ElementByIndex(entry, 1)) <> 'Amount') then
    Stop('unexpected resistance entry: ' + Name(rec));
  SetNativeValue(ElementByIndex(entry, 1), rating);
  SetLink(ElementByIndex(entry, 0), damageType);
end;

{ xEdit reads the Cryolator's first parts template, which has no name, together with the name and the Editor Only
  mark of the second one, and writes them back on the first. This puts both back on the second. }
procedure RestoreCryolatorTemplates(rec: IInterface);
var
  list, first, second: IInterface;
  text: string;
begin
  list := ElementByPath(rec, 'Object Template\Combinations');
  if ElementCount(list) <> 2 then Stop('unexpected templates: ' + Name(rec));
  first := ElementByIndex(list, 0);
  second := ElementByIndex(list, 1);
  if not Assigned(ElementBySignature(first, 'OBTF')) or not Assigned(ElementBySignature(first, 'FULL'))
    or Assigned(ElementBySignature(second, 'OBTF')) or Assigned(ElementBySignature(second, 'FULL')) then
    Stop('unexpected template names: ' + Name(rec));
  text := GetEditValue(ElementBySignature(first, 'FULL'));
  if text <> 'Default Epic' then Stop('unexpected template name: ' + text);
  Remove(ElementBySignature(first, 'OBTF'));
  Remove(ElementBySignature(first, 'FULL'));
  Add(second, 'OBTF', True);
  Add(second, 'FULL', True);
  SetEditValue(ElementBySignature(second, 'FULL'), text);
end;

procedure Build(line: string);
var
  action, sig, text: string;
  winner, rec, damageType, resistance: IInterface;
  changed: integer;
begin
  action := Field(line, 0);
  sig := Field(line, 1);
  winner := WinningOverride(OwnRecord(Field(line, 2), sig, StrToInt('$' + Field(line, 3))));
  if not SameText(GetFileName(GetFile(winner)), Field(line, 5)) then
    Stop(Name(winner) + ' now comes from ' + GetFileName(GetFile(winner)) + ', not ' + Field(line, 5));

  if (action = 'electric') or (action = 'pulse') then begin
    damageType := OwnRecord('Fallout4.esm', 'DMGT', $060A80);
    resistance := OwnRecord('Fallout4.esm', 'AVIF', $0002E6);
  end else if action = 'cryo' then begin
    damageType := OwnRecord('Fallout4.esm', 'DMGT', $060A83);
    resistance := OwnRecord('Fallout4.esm', 'AVIF', $0002E7);
  end else if (action = 'fire') or (action = 'rating') then begin
    damageType := OwnRecord('Fallout4.esm', 'DMGT', $060A82);
    resistance := OwnRecord('Fallout4.esm', 'AVIF', $0002E5);
  end else
    Stop('unknown action: ' + action);

  AllowMaster(Field(line, 2));
  AllowMaster(GetFileName(GetFile(winner)));
  AllowMastersOf(GetFile(winner));
  SafeAddMasters(winner, output, False);
  rec := wbCopyElementToFile(winner, output, False, True);
  if not Assigned(rec) then Stop('not copied: ' + Name(winner));

  if action = 'rating' then begin
    AddRating(rec, damageType, StrToInt(Field(line, 6)));
    changed := 1;
  end else if action = 'pulse' then
    { the base game's pulse effect is the plasma one }
    changed := Relink(ElementByPath(rec, 'Effects'), OwnRecord('Fallout4.esm', 'MGEF', StrToInt('$' + Field(line, 6))),
      OwnRecord('Fallout4.esm', 'MGEF', $0856FC), '')
  else if sig = 'MGEF' then
    changed := Relink(rec, OwnRecord('Fallout4.esm', 'AVIF', $0002EB), resistance, 'Resist Value')
  else if sig = 'WEAP' then
    changed := Relink(ElementBySignature(rec, 'DAMA'), OwnRecord('Fallout4.esm', 'DMGT', $060A81), damageType, '')
  else
    changed := Relink(ElementBySignature(rec, 'DATA'), OwnRecord('Fallout4.esm', 'DMGT', $060A81), damageType, '');
  if changed = 0 then Stop('nothing to change: ' + Name(rec));
  if (sig = 'WEAP') and (Field(line, 3) = '171B2B') then RestoreCryolatorTemplates(rec);

  { The base game keeps names in separate files, so the copy may hold a number instead. }
  text := Field(line, 7);
  if text <> '' then SetElementEditValues(rec, 'FULL', text);
  if GetElementEditValues(rec, 'FULL') <> text then Stop('wrong name: ' + Name(rec));

  report.Add(action + #9 + IntToStr(changed) + #9 + Name(rec) + #9 + 'from ' + GetFileName(GetFile(winner)));
end;

function Initialize: integer;
var
  targets: TStringList;
  stream: TFileStream;
  i: integer;
begin
  Result := 1;
  report := TStringList.Create;
  targets := TStringList.Create;
  try
    try
      targets.LoadFromFile(ScriptsPath + 'targets.tsv');
      output := AddNewFileName(OutputName, True);
      if not Assigned(output) then Stop('could not create ' + OutputName);
      for i := 1 to targets.Count - 1 do
        if targets[i] <> '' then Build(targets[i]);
      CheckMasters(output);
      CleanMasters(output);
      stream := TFileStream.Create(ScriptsPath + OutputName, fmCreate);
      try
        FileWriteToStream(output, stream, False);
      finally
        stream.Free;
      end;
      report.Add('RESULT: OK');
    except
      on E: Exception do begin
        report.Add('FAIL: ' + E.Message);
        if Assigned(output) then DiscardFile(output);
      end;
    end;
  finally
    report.Add('DONE');
    report.SaveToFile(ScriptsPath + 'report.txt');
    targets.Free;
    report.Free;
  end;
end;

end.
