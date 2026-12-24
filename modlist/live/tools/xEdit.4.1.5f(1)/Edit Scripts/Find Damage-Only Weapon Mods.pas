{
  Find Damage-Only Weapon Mods
  
  Identifies constructable object mods (OMODs) that:
  1. Primarily just increase damage
  2. Are receiver upgrades (aside from default receivers)
  
  This helps identify weapon mods that are simple damage upgrades.
}
unit FindDamageOnlyMods;

var
  OutputList: TStringList;
  DamageModCount: integer;
  ReceiverCount: integer;

//===========================================================================
// Initialize
function Initialize: integer;
begin
  Result := 0;
  OutputList := TStringList.Create;
  DamageModCount := 0;
  ReceiverCount := 0;
  
  AddMessage('============================================');
  AddMessage('Finding Damage-Only Weapon Mods');
  AddMessage('============================================');
  AddMessage('');
end;

//===========================================================================
// Check if this is a receiver mod
function IsReceiverMod(omod: IInterface): Boolean;
var
  attachPoint: string;
  fullName: string;
begin
  Result := False;
  
  // Check attach point - receivers typically attach to ap_gun_Receiver
  attachPoint := GetEditValue(ElementByPath(omod, 'DATA\Attach Point'));
  if Pos('Receiver', attachPoint) > 0 then begin
    Result := True;
    Exit;
  end;
  
  // Also check the name
  fullName := GetEditValue(ElementByPath(omod, 'FULL'));
  if (Pos('Receiver', fullName) > 0) or (Pos('receiver', fullName) > 0) then begin
    Result := True;
    Exit;
  end;
end;

//===========================================================================
// Check if this is a default receiver
function IsDefaultReceiver(omod: IInterface): Boolean;
var
  fullName: string;
  edid: string;
begin
  Result := False;
  
  fullName := GetEditValue(ElementByPath(omod, 'FULL'));
  edid := EditorID(omod);
  
  if (Pos('Standard', fullName) > 0) or 
     (Pos('Default', fullName) > 0) or
     (Pos('standard', edid) > 0) or
     (Pos('default', edid) > 0) then begin
    Result := True;
  end;
end;

//===========================================================================
// Count significant property modifications
function CountSignificantProperties(omod: IInterface): integer;
var
  properties: IInterface;
  i: integer;
  prop: IInterface;
  propFunc: string;
  value1: string;
begin
  Result := 0;
  
  // Get the DATA\Properties array
  properties := ElementByPath(omod, 'DATA\Properties');
  if not Assigned(properties) then
    Exit;
  
  for i := 0 to ElementCount(properties) - 1 do begin
    prop := ElementByIndex(properties, i);
    propFunc := GetEditValue(ElementByPath(prop, 'Value 1\Function'));
    value1 := GetEditValue(ElementByPath(prop, 'Value 1'));
    
    // Skip if it's a SET operation with 0 (essentially doing nothing)
    if (propFunc = 'SET') and (value1 = '0.000000') then
      Continue;
    
    // Count this as a significant property
    Inc(Result);
  end;
end;

//===========================================================================
// Check if the mod has damage-related properties
function HasDamageProperty(omod: IInterface): Boolean;
var
  properties: IInterface;
  i: integer;
  prop: IInterface;
  propType: string;
begin
  Result := False;
  
  properties := ElementByPath(omod, 'DATA\Properties');
  if not Assigned(properties) then
    Exit;
  
  for i := 0 to ElementCount(properties) - 1 do begin
    prop := ElementByIndex(properties, i);
    propType := GetEditValue(ElementByPath(prop, 'Property'));
    
    if (Pos('Damage', propType) > 0) or (Pos('AttackDamage', propType) > 0) then begin
      Result := True;
      Exit;
    end;
  end;
end;

//===========================================================================
// Get property summary
function GetPropertySummary(omod: IInterface): string;
var
  properties: IInterface;
  i: integer;
  prop: IInterface;
  propType: string;
  propFunc: string;
  value1: string;
begin
  Result := '';
  
  properties := ElementByPath(omod, 'DATA\Properties');
  if not Assigned(properties) then begin
    Result := '(no properties)';
    Exit;
  end;
  
  for i := 0 to ElementCount(properties) - 1 do begin
    prop := ElementByIndex(properties, i);
    propType := GetEditValue(ElementByPath(prop, 'Property'));
    propFunc := GetEditValue(ElementByPath(prop, 'Value 1\Function'));
    value1 := GetEditValue(ElementByPath(prop, 'Value 1'));
    
    // Skip SET operations with 0
    if (propFunc = 'SET') and (value1 = '0.000000') then
      Continue;
    
    if Result <> '' then
      Result := Result + ', ';
    
    Result := Result + propType + ' ' + propFunc + ' ' + value1;
  end;
  
  if Result = '' then
    Result := '(no significant properties)';
end;

//===========================================================================
// Process - called for each selected record
function Process(e: IInterface): integer;
var
  formID: string;
  edid: string;
  fullName: string;
  propCount: integer;
  propSummary: string;
  isReceiver: Boolean;
  isDefault: Boolean;
  pluginName: string;
  reportThis: Boolean;
begin
  Result := 0;
  
  // Only process OMOD records
  if Signature(e) <> 'OMOD' then
    Exit;
  
  edid := EditorID(e);
  fullName := GetEditValue(ElementByPath(e, 'FULL'));
  formID := IntToHex(GetLoadOrderFormID(e), 8);
  pluginName := GetFileName(GetFile(e));
  
  isReceiver := IsReceiverMod(e);
  isDefault := IsDefaultReceiver(e);
  propCount := CountSignificantProperties(e);
  propSummary := GetPropertySummary(e);
  
  reportThis := False;
  
  // Report if it's a receiver that's not default
  if isReceiver and not isDefault then begin
    OutputList.Add('RECEIVER | ' + pluginName + ' | ' + formID + ' | ' + fullName + ' | ' + edid);
    OutputList.Add('  Properties: ' + propSummary);
    OutputList.Add('');
    Inc(ReceiverCount);
    reportThis := True;
  end;
  
  // Report if it has damage property and 2 or fewer total properties (likely just damage buff)
  if HasDamageProperty(e) and (propCount <= 2) and not reportThis then begin
    OutputList.Add('DAMAGE-ONLY | ' + pluginName + ' | ' + formID + ' | ' + fullName + ' | ' + edid);
    OutputList.Add('  Properties: ' + propSummary);
    OutputList.Add('');
    Inc(DamageModCount);
  end;
end;

//===========================================================================
// Finalize
function Finalize: integer;
var
  i: integer;
begin
  Result := 0;
  
  AddMessage('============================================');
  AddMessage('RESULTS:');
  AddMessage('============================================');
  AddMessage('');
  
  for i := 0 to OutputList.Count - 1 do
    AddMessage(OutputList[i]);
  
  AddMessage('============================================');
  AddMessage('Found ' + IntToStr(ReceiverCount) + ' non-default receiver mod(s)');
  AddMessage('Found ' + IntToStr(DamageModCount) + ' damage-only mod(s)');
  AddMessage('============================================');
  
  OutputList.Free;
end;

end.
