{
  Copy WZMD (Zoom) Records for Selected Weapons
  
  This script copies all WZMD records referenced by selected WEAP records
  into the plugin that contains those weapons.
}
unit CopyZoomRecords;

var
  targetPlugin: IwbFile;
  processedZooms: TStringList;

function Initialize: integer;
begin
  Result := 0;
  processedZooms := TStringList.Create;
  processedZooms.Sorted := True;
  processedZooms.Duplicates := dupIgnore;
end;

function Process(e: IInterface): integer;
var
  weaponFile: IwbFile;
  zoomRecord: IInterface;
  zoomFormID: Cardinal;
  zoomFile: IwbFile;
  zoomEditorID: string;
  copiedZoom: IInterface;
begin
  Result := 0;
  
  // Only process WEAP records
  if Signature(e) <> 'WEAP' then
    Exit;
  
  // Get the file containing this weapon
  weaponFile := GetFile(e);
  
  // Look for WZMD reference in the weapon - search through all subrecords
  zoomRecord := nil;
  
  // Try common paths first
  if not Assigned(zoomRecord) then
    zoomRecord := LinksTo(ElementByPath(e, 'DNAM\Zoom'));
  if not Assigned(zoomRecord) then
    zoomRecord := LinksTo(ElementByPath(e, 'Data\Zoom'));
  if not Assigned(zoomRecord) then
    zoomRecord := LinksTo(ElementByPath(e, 'WZMD - Zoom'));
  if not Assigned(zoomRecord) then
    zoomRecord := LinksTo(ElementByName(e, 'WZMD - Zoom'));
  
  if not Assigned(zoomRecord) then begin
    AddMessage('  No WZMD record found for: ' + FullPath(e));
    Exit;
  end;
  
  // Check if this is actually a ZOOM record
  if Signature(zoomRecord) <> 'ZOOM' then begin
    AddMessage('  Referenced record is not a ZOOM: ' + Signature(zoomRecord));
    Exit;
  end;
  
  zoomFormID := GetLoadOrderFormID(zoomRecord);
  zoomEditorID := EditorID(zoomRecord);
  zoomFile := GetFile(zoomRecord);
  
  // Skip if already processed
  if processedZooms.IndexOf(IntToHex(zoomFormID, 8)) >= 0 then begin
    AddMessage('  WZMD already processed: ' + zoomEditorID + ' [' + IntToHex(zoomFormID, 8) + ']');
    Exit;
  end;
  
  // Skip if WZMD is already in the target file
  if SameText(GetFileName(zoomFile), GetFileName(weaponFile)) then begin
    AddMessage('  WZMD already in target file: ' + zoomEditorID);
    processedZooms.Add(IntToHex(zoomFormID, 8));
    Exit;
  end;
  
  // Copy WZMD record to weapon's file
  AddMessage('Copying WZMD: ' + zoomEditorID + ' from ' + GetFileName(zoomFile) + ' to ' + GetFileName(weaponFile));
  
  try
    copiedZoom := wbCopyElementToFile(zoomRecord, weaponFile, False, True);
    if Assigned(copiedZoom) then begin
      AddMessage('  Successfully copied WZMD: ' + EditorID(copiedZoom));
      processedZooms.Add(IntToHex(zoomFormID, 8));
    end else begin
      AddMessage('  Failed to copy WZMD: ' + zoomEditorID);
    end;
  except
    on Ex: Exception do
      AddMessage('  Exception copying WZMD: ' + Ex.Message);
  end;
end;

function Finalize: integer;
begin
  Result := 0;
  AddMessage('');
  AddMessage('Processed ' + IntToStr(processedZooms.Count) + ' WZMD records.');
  processedZooms.Free;
end;

end.
