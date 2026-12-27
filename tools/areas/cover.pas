{
  Builds AreasCover.esp from lexington-cover.txt, which lies next to this script. cover.py writes that file.
  Each line becomes one placed piece in the persistent cell of the Commonwealth, so no other cell changes and
  precombined meshes and navmeshes stay valid. "Is Full LOD" keeps the pieces drawn beyond the loaded cells.
  Load only Fallout4.esm. Any surprise stops the build, and no plugin is written.
}
unit AreasCover;

uses ClaudeMasters;

const
  OutputName = 'AreasCover.esp';
  Persistent = $400;
  FullLOD = $10000;

var
  report: TStringList;
  output: IInterface;

procedure Stop(text: string);
begin
  raise Exception.Create(text);
end;

function Initialize: integer;
var
  layout, part: TStringList;
  stream: TFileStream;
  game, source, cell, world, base, piece: IInterface;
  i, count: integer;
begin
  Result := 1;
  report := TStringList.Create;
  layout := TStringList.Create;
  part := TStringList.Create;
  part.Delimiter := ' ';
  try
    try
      layout.LoadFromFile(ScriptsPath + 'lexington-cover.txt');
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

      count := 0;
      for i := 0 to layout.Count - 1 do begin
        if Trim(layout[i]) = '' then Continue;
        part.DelimitedText := Trim(layout[i]);
        if part.Count <> 7 then Stop('line ' + IntToStr(i + 1) + ' has ' + IntToStr(part.Count) + ' parts');
        base := RecordByFormID(game, StrToInt('$' + part[0]), False);
        if Signature(base) <> 'STAT' then Stop(part[0] + ' is no static');
        piece := Add(cell, 'REFR', True);
        if not Assigned(piece) then Stop('no piece added for line ' + IntToStr(i + 1));
        SetElementEditValues(piece, 'NAME', IntToHex(GetLoadOrderFormID(base), 8));
        if GetLoadOrderFormID(LinksTo(ElementByPath(piece, 'NAME'))) <> GetLoadOrderFormID(base) then Stop('wrong base in line ' + IntToStr(i + 1));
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
    part.Free;
    layout.Free;
    report.Free;
  end;
end;

end.
