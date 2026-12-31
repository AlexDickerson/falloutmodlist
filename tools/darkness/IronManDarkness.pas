unit IronManDarkness;

uses ClaudeMasters;

const
  OutputName = 'IronManDarkness.esp';
  AmbientBlock = 'Directional Ambient Lighting Colors';
  CellAmbient = 'Ambient Colors';

var
  patch: IInterface;
  report, settings, copies: TStringList;
  localSky, night, interior, adaptation, weathers, rooms, templates, images: integer;

procedure Require(ok: Boolean; msg: string);
begin
  if not ok then raise Exception.Create(msg);
end;

function Percent(i: integer; key: string): integer;
begin
  Result := StrToInt(settings.Values[key]);
  Require(settings[i] = key + '=' + IntToStr(Result), 'invalid row ' + key);
  Require((Result > 0) and (Result <= 100), 'out of range ' + key);
  report.Add(settings[i]);
end;

function Need(e: IInterface; path: string): IInterface;
begin
  Result := ElementByPath(e, path);
  Require(Assigned(Result), 'missing ' + path);
end;

function IDText(e: IInterface): string;
begin
  Result := IntToHex(GetLoadOrderFormID(e), 8);
end;

function Duplicate(src: IInterface; fresh: Boolean): IInterface;
begin
  report.Add(Signature(src) + ' ' + IDText(src) + ' from ' + GetFileName(GetFile(src)));
  AllowMaster(GetFileName(GetFile(src)));
  AllowMastersOf(GetFile(src));
  SafeAddMasters(src, patch, False);
  Result := wbCopyElementToFile(src, patch, fresh, True);
  Require(Assigned(Result), 'copy failed');
  Require(IsMaster(Result) = fresh, 'wrong copy type');
  if fresh then begin
    Require((FormID(Result) and $FFFFFF) >= $800, 'low light form');
    Require((FormID(Result) and $FFFFFF) <= $FFF, 'light range exhausted');
  end else Require(IDText(src) = IDText(Result), 'wrong override');
end;

procedure Channel(color: IInterface; key: string; pct: integer);
var e: IInterface;
    value: integer;
begin
  e := Need(color, key);
  value := (GetNativeValue(e) * pct + 50) div 100;
  SetNativeValue(e, value);
  Require(GetNativeValue(e) = value, 'RGB write failed');
end;

procedure RGB(color: IInterface; pct: integer);
begin
  Channel(color, 'Red', pct);
  Channel(color, 'Green', pct);
  Channel(color, 'Blue', pct);
end;

procedure Axes(block: IInterface; pct: integer);
var i: integer;
    axesGroup: IInterface;
begin
  axesGroup := Need(block, 'Directional');
  Require(ElementCount(axesGroup) = 6, 'expected six ambient colors');
  for i := 0 to 5 do RGB(ElementByIndex(axesGroup, i), pct);
end;

procedure Lighting(data, ambient: IInterface; mask: integer);
begin
  if (mask and 1) <> 0 then begin
    RGB(Need(data, 'Ambient Color'), interior);
    Axes(ambient, interior);
  end;
  if (mask and 2) <> 0 then RGB(Need(data, 'Directional Color'), interior);
  if (mask and 4) <> 0 then begin
    RGB(Need(data, 'Fog Color Near'), interior);
    RGB(Need(data, 'Fog Color Far'), interior);
    if ElementCount(ElementByPath(data, 'Fog Color High Near')) > 0 then
      RGB(Need(data, 'Fog Color High Near'), interior);
    if ElementCount(ElementByPath(data, 'Fog Color High Far')) > 0 then
      RGB(Need(data, 'Fog Color High Far'), interior);
  end;
end;

{ A shared source gets one private copy. Only the intended links move. }
procedure Redirect(rec: IInterface; path, sig: string);
var link, src, dest, gray: IInterface;
    key: string;
    value: double;
begin
  link := ElementByPath(rec, path);
  if not Assigned(link) then Exit;
  if GetNativeValue(link) = 0 then Exit;
  src := LinksTo(link);
  Require(Assigned(src), 'broken ' + path);
  src := WinningOverride(src);
  Require(Assigned(src), 'missing winner ' + path);
  Require((Signature(src) = sig) and not GetIsDeleted(src), 'invalid ' + sig);
  key := 'IMDark' + sig + IDText(src);
  if copies.IndexOf(key) < 0 then begin
    dest := Duplicate(src, True);
    SetElementEditValues(dest, 'EDID', key);
    Require(EditorID(dest) = key, 'new editor ID failed');
    if sig = 'LGTM' then begin
      Lighting(Need(dest, 'DATA'), Need(dest, 'DALC'), 7);
      Inc(templates);
    end else begin
      gray := Need(dest, 'HNAM\Middle Gray');
      value := GetNativeValue(gray) * adaptation / 100.0;
      SetNativeValue(gray, value);
      Require(Abs(GetNativeValue(gray) - value) < 0.0001, 'gray write failed');
      Inc(images);
    end;
    copies.Add(key);
  end else begin
    dest := MainRecordByEditorID(GroupBySignature(patch, sig), key);
    Require(Assigned(dest), 'lost copy ' + key);
  end;
  SetEditValue(link, IDText(dest));
  Require(IDText(LinksTo(link)) = IDText(dest), 'redirect failed ' + path);
end;

procedure Weather(src: IInterface);
var rec, colors, clouds, block: IInterface;
    i: integer;
begin
  if (night = 100) and (adaptation = 100) then Exit;
  rec := Duplicate(src, False);
  if night <> 100 then begin
    colors := Need(rec, 'NAM0');
    Require(ElementCount(colors) >= 17, 'short weather palette');
    for i := 0 to ElementCount(colors) - 1 do begin
      block := ElementByIndex(colors, i);
      { Leave unknown, stars, water and glare alone. }
      { Older records leave the high fog slots empty. }
      if (i <> 2) and (i <> 6) and (i <> 14) and (i <> 15) and (i <> 16) and
        (ElementCount(block) > 0) then
        RGB(Need(block, 'Night'), night);
    end;
    clouds := ElementByPath(rec, 'PNAM');
    if Assigned(clouds) then
      for i := 0 to ElementCount(clouds) - 1 do
        RGB(Need(ElementByIndex(clouds, i), 'Night'), night);
    block := Need(rec, AmbientBlock);
    Require(ElementCount(block) >= 4, 'missing night ambient');
    Axes(ElementByIndex(block, 3), night);
  end;
  if adaptation <> 100 then Redirect(rec, 'IMSP\Night', 'IMGS');
  Inc(weathers);
end;

procedure CheckCarry(src, rec: IInterface; path: string);
var beforeField, afterField: IInterface;
begin
  beforeField := ElementByPath(src, path);
  afterField := ElementByPath(rec, path);
  Require(Assigned(beforeField) = Assigned(afterField), 'lost or added ' + path);
  if Assigned(beforeField) then begin
    Require(ElementCount(beforeField) = ElementCount(afterField), 'size changed ' + path);
    if (path = 'VISI') or (path = 'PCMB') then
      Require(GetEditValue(beforeField) = GetEditValue(afterField), 'timestamp changed ' + path);
  end;
end;

function HasLink(e: IInterface; path: string): Boolean;
var link: IInterface;
begin
  link := ElementByPath(e, path);
  Result := False;
  if Assigned(link) then Result := GetNativeValue(link) <> 0;
end;

procedure Room(src: IInterface);
var rec, data, tmp: IInterface;
    flags, mask: integer;
begin
  if (interior = 100) and (adaptation = 100) then Exit;
  flags := GetElementNativeValues(src, 'DATA');
  if (flags and 1) = 0 then Exit;
  if (flags and $400) <> 0 then
    if not HasLink(src, 'LTMP') and not HasLink(src, 'XCIM') then Exit;
  if interior = 100 then
    if not HasLink(src, 'XCIM') then Exit;
  if not ElementExists(src, 'XCLL') then Exit;
  rec := Duplicate(src, False);
  if interior <> 100 then begin
    { For sky-lit rooms test the local rig while retaining Show Sky. }
    if (localSky = 1) and ((flags and $100) <> 0) then begin
      SetElementNativeValues(rec, 'DATA', flags - $100);
      Require(GetElementNativeValues(rec, 'DATA') = flags - $100, 'wrong flags');
    end;
    data := Need(rec, 'XCLL');
    mask := 0;
    tmp := ElementByPath(rec, 'LTMP');
    if Assigned(tmp) then
      if GetNativeValue(tmp) <> 0 then mask := GetNativeValue(Need(data, 'Inherits')) and 7;
    if mask <> 0 then Redirect(rec, 'LTMP', 'LGTM');
    Lighting(data, ElementByPath(data, CellAmbient), 7 - mask);
  end;
  if adaptation <> 100 then Redirect(rec, 'XCIM', 'IMGS');
  CheckCarry(src, rec, 'VISI');
  CheckCarry(src, rec, 'PCMB');
  CheckCarry(src, rec, 'XPRI');
  CheckCarry(src, rec, 'XCRI');
  Inc(rooms);
end;

{ Only visit the top CELL group, block and sub-block. Never enter child groups. }
procedure Visit(group: IInterface; depth: integer; sig: string);
var i: integer;
    item, src: IInterface;
begin
  if not Assigned(group) then Exit;
  for i := 0 to ElementCount(group) - 1 do begin
    item := ElementByIndex(group, i);
    if depth > 0 then Visit(item, depth - 1, sig)
    else if Signature(item) = sig then
      if IsMaster(item) then begin
        src := WinningOverride(item);
        Require(Assigned(src), 'missing winner ' + IDText(item));
        if not GetIsDeleted(src) then begin
          if sig = 'WTHR' then Weather(src) else Room(src);
        end;
      end;
  end;
end;

procedure Build;
var i, inputs: integer;
    f: IInterface;
    stream: TFileStream;
    names: TStringList;
begin
  settings.LoadFromFile(ScriptsPath + 'strength.ini');
  Require(settings.Count = 4, 'expected four settings');
  Require((settings[3] = 'localSky=0') or (settings[3] = 'localSky=1'), 'bad sky switch');
  localSky := StrToInt(settings.Values['localSky']);
  report.Add(settings[3]);
  night := Percent(0, 'night');
  interior := Percent(1, 'interior');
  adaptation := Percent(2, 'adaptation');
  Require(night + interior + adaptation < 300, 'all disabled');
  Require(not FileExists(ScriptsPath + OutputName), 'stale output');
  weathers := 0;
  rooms := 0;
  templates := 0;
  images := 0;
  inputs := FileCount;
  names := TStringList.Create;
  try
    for i := 0 to inputs - 1 do names.Add(GetFileName(FileByIndex(i)));
    Require(names.IndexOf(OutputName) < 0, 'patch already loaded');
    Require(names.IndexOf('Lightweight Lighting.esp') >= 0, 'missing lighting');
    Require(names.IndexOf('TrueStorms - Lightweight Lighting.esp') >= 0, 'missing weather patch');
    Require(names.IndexOf('prp.esp') >= 0, 'missing PRP');
  finally
    names.Free;
  end;
  patch := AddNewFileName(OutputName, True);
  Require(Assigned(patch), 'cannot create patch');
  SetElementNativeValues(ElementByIndex(patch, 0), 'HEDR\Next Object ID', $800);
  for i := 0 to inputs - 1 do begin
    f := FileByIndex(i);
    Visit(GroupBySignature(f, 'WTHR'), 0, 'WTHR');
    Visit(GroupBySignature(f, 'CELL'), 2, 'CELL');
  end;
  report.Add('WTHR ' + IntToStr(weathers) + ' CELL ' + IntToStr(rooms) +
    ' LGTM ' + IntToStr(templates) + ' IMGS ' + IntToStr(images));
  if night < 100 then Require(weathers > 0, 'no weather');
  if interior < 100 then Require((rooms > 0) and (templates > 0), 'no inherited interiors');
  if adaptation < 100 then Require(images > 0, 'no image spaces');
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
  settings := TStringList.Create;
  copies := TStringList.Create;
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
    copies.Free;
    settings.Free;
    report.Free;
  end;
end;

end.
