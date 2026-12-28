{
  Builds AreasCover.esp from lexington-cover.txt (made by cover.py), beacon-hill-cover.txt and sanctuary-mist.txt (made by mist.py),
  which lie next to this script.
  Each line becomes one placed piece in the persistent cell of the Commonwealth, so no other cell changes and
  precombined meshes and navmeshes stay valid. "Is Full LOD" keeps the pieces drawn beyond the loaded cells.
  A line with a scale and a group is a tower. The game's distant models of whole buildings are markers, which are never drawn
  themselves, so each gets a copy that isn't one. Towers hang on one enable parent, record 800, which the plugin switches.
  A line with a scale and no group is mist. It is a moving effect, so it is drawn only near the player.
  Load only Fallout4.esm. Any surprise stops the build, and no plugin is written.
}
unit AreasCover;

uses ClaudeMasters;

const
  OutputName = 'AreasCover.esp';
  Persistent = $400;
  FullLOD = $10000;
  Disabled = $800;
  DistantLOD = $8000;
  Marker = $800000;

var
  report: TStringList;
  output: IInterface;

procedure Stop(text: string);
begin
  raise Exception.Create(text);
end;

{ The copy of a distant model that can be drawn. Made once for each model. }
function Drawable(base: IInterface; made: TStringList): IInterface;
var
  key: string;
  i: integer;
begin
  key := IntToHex(GetLoadOrderFormID(base), 8);
  i := made.IndexOf(key);
  if i >= 0 then begin
    Result := ObjectToElement(made.Objects[i]);
    Exit;
  end;
  Result := wbCopyElementToFile(base, output, True, True);
  if not Assigned(Result) then Stop('no copy of ' + Name(base));
  SetElementEditValues(Result, 'EDID', 'AreasTower_' + EditorID(base));
  SetElementNativeValues(Result, 'Record Header\Record Flags', GetElementNativeValues(Result, 'Record Header\Record Flags') and not (DistantLOD or Marker));
  RemoveElement(Result, 'MNAM');
  made.AddObject(key, Result);
end;

function Initialize: integer;
var
  layout, part, more, made: TStringList;
  stream: TFileStream;
  game, source, cell, world, base, piece, parent: IInterface;
  i, count: integer;
  tower, mist: boolean;
begin
  Result := 1;
  report := TStringList.Create;
  layout := TStringList.Create;
  part := TStringList.Create;
  part.Delimiter := ' ';
  more := TStringList.Create;
  made := TStringList.Create;
  try
    try
      layout.LoadFromFile(ScriptsPath + 'lexington-cover.txt');
      more.LoadFromFile(ScriptsPath + 'beacon-hill-cover.txt');
      layout.AddStrings(more);
      more.LoadFromFile(ScriptsPath + 'sanctuary-mist.txt');
      layout.AddStrings(more);
      game := FileByIndex(0);
      if not SameText(GetFileName(game), 'Fallout4.esm') then Stop('Fallout4.esm is not the first plugin');
      source := RecordByFormID(game, $018AA2, False);
      if Signature(source) <> 'CELL' then Stop('018AA2 is no cell');
      if (GetElementNativeValues(source, 'Record Header\Record Flags') and Persistent) = 0 then Stop('018AA2 is not the persistent cell');

      output := AddNewFileName(OutputName, True);
      if not Assigned(output) then Stop('could not create ' + OutputName);
      { A light plugin's own records start at 800, and xEdit would start them at 1. }
      SetElementNativeValues(ElementByIndex(output, 0), 'HEDR\Next Object ID', $800);
      AllowMaster('Fallout4.esm');
      SafeAddMasters(source, output, False);
      cell := wbCopyElementToFile(source, output, False, True);
      if not Assigned(cell) then Stop('the persistent cell was not copied');
      world := LinksTo(ElementByName(cell, 'Worldspace'));
      if not Assigned(world) then Stop('the copied cell has no worldspace');
      world := RecordByFormID(output, $00003C, True);
      if not SameText(GetFileName(GetFile(world)), OutputName) then Stop('the worldspace was not copied');
      { The base game keeps names in separate files, so the copy may hold a number instead. }
      SetElementEditValues(world, 'FULL', 'Commonwealth');

      parent := Add(cell, 'REFR', True);
      if not Assigned(parent) then Stop('no enable parent added');
      SetElementEditValues(parent, 'NAME', '0000003B');
      if EditorID(LinksTo(ElementByPath(parent, 'NAME'))) <> 'XMarker' then Stop('0000003B is no XMarker');
      SetElementNativeValues(parent, 'Record Header\Record Flags', Persistent or Disabled);
      Add(parent, 'DATA', True);
      SetElementEditValues(parent, 'DATA\Position\X', '15000');
      SetElementEditValues(parent, 'DATA\Position\Y', '-2500');
      if (GetLoadOrderFormID(parent) and $FFF) <> $800 then Stop('the enable parent is ' + IntToHex(GetLoadOrderFormID(parent), 8));

      count := 0;
      for i := 0 to layout.Count - 1 do begin
        if Trim(layout[i]) = '' then Continue;
        part.DelimitedText := Trim(layout[i]);
        tower := part.Count = 9;
        mist := part.Count = 8;
        if (part.Count <> 7) and not (tower or mist) then Stop('line ' + IntToStr(i + 1) + ' has ' + IntToStr(part.Count) + ' parts');
        base := RecordByFormID(game, StrToInt('$' + part[0]), False);
        if mist then begin
          if Signature(base) <> 'MSTT' then Stop(part[0] + ' is no movable static');
        end else if Signature(base) <> 'STAT' then Stop(part[0] + ' is no static');
        if tower then base := Drawable(base, made);
        piece := Add(cell, 'REFR', True);
        if not Assigned(piece) then Stop('no piece added for line ' + IntToStr(i + 1));
        SetElementEditValues(piece, 'NAME', IntToHex(GetLoadOrderFormID(base), 8));
        if GetLoadOrderFormID(LinksTo(ElementByPath(piece, 'NAME'))) <> GetLoadOrderFormID(base) then Stop('wrong base in line ' + IntToStr(i + 1));
        if tower then begin
          SetElementNativeValues(piece, 'Record Header\Record Flags', Persistent or FullLOD or Disabled);
          Add(piece, 'XESP', True);
          SetElementEditValues(piece, 'XESP\Reference', IntToHex(GetLoadOrderFormID(parent), 8));
          Add(piece, 'XSCL', True);
          SetElementEditValues(piece, 'XSCL', part[7]);
        end else if mist then begin
          SetElementNativeValues(piece, 'Record Header\Record Flags', Persistent);
          Add(piece, 'XSCL', True);
          SetElementEditValues(piece, 'XSCL', part[7]);
        end else
          SetElementNativeValues(piece, 'Record Header\Record Flags', Persistent or FullLOD);
        Add(piece, 'DATA', True);
        SetElementEditValues(piece, 'DATA\Position\X', part[1]);
        SetElementEditValues(piece, 'DATA\Position\Y', part[2]);
        SetElementEditValues(piece, 'DATA\Position\Z', part[3]);
        SetElementEditValues(piece, 'DATA\Rotation\X', part[4]);
        SetElementEditValues(piece, 'DATA\Rotation\Y', part[5]);
        SetElementEditValues(piece, 'DATA\Rotation\Z', part[6]);
        report.Add(Name(piece) + #9 + GetElementEditValues(piece, 'DATA\Position\X') + #9 + GetElementEditValues(piece, 'DATA\Position\Y') + #9 +
          GetElementEditValues(piece, 'DATA\Position\Z') + #9 + GetElementEditValues(piece, 'DATA\Rotation\X') + #9 +
          GetElementEditValues(piece, 'DATA\Rotation\Y') + #9 + GetElementEditValues(piece, 'DATA\Rotation\Z') + #9 +
          IntToHex(GetElementNativeValues(piece, 'Record Header\Record Flags'), 8));
        count := count + 1;
      end;
      if count = 0 then Stop('the layout is empty');
      CheckMasters(output);
      stream := TFileStream.Create(ScriptsPath + OutputName, fmCreate);
      try
        FileWriteToStream(output, stream, False);
      finally
        stream.Free;
      end;
      report.Add(IntToStr(count) + ' pieces');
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
    made.Free;
    more.Free;
    part.Free;
    layout.Free;
    report.Free;
  end;
end;

end.
