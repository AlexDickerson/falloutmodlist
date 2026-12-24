{
  Set Weapon Damage to Zero
  
  Sets the damage value of all selected WEAP records to 0.
  Only modifies records that are editable in the selected plugin.
}
unit SetWeaponDamageZero;

var
  UpdatedCount: integer;

//===========================================================================
// Initialize
function Initialize: integer;
begin
  Result := 0;
  UpdatedCount := 0;
  
  AddMessage('============================================');
  AddMessage('Setting Weapon Damage to 0');
  AddMessage('============================================');
  AddMessage('');
end;

//===========================================================================
// Process each selected record
function Process(e: IInterface): integer;
var
  sig: string;
  edid: string;
  formID: string;
  damageElement: IInterface;
begin
  Result := 0;
  
  sig := Signature(e);
  
  // Only process WEAP records
  if sig <> 'WEAP' then begin
    AddMessage('Skipping non-WEAP: ' + sig);
    Exit;
  end;
  
  edid := EditorID(e);
  formID := IntToHex(GetLoadOrderFormID(e), 8);
  
  // Check if record is editable
  if not IsEditable(e) then begin
    AddMessage('Skipping read-only: ' + edid + ' (' + formID + ')');
    Exit;
  end;
  
  // Find and set the damage value
  // In FO4, weapon damage is in DNAM\Damage - Base
  damageElement := ElementByPath(e, 'DNAM\Damage - Base');
  if not Assigned(damageElement) then begin
    AddMessage('No damage field found: ' + edid + ' (' + formID + ')');
    Exit;
  end;
  
  SetEditValue(damageElement, '0');
  Inc(UpdatedCount);
  AddMessage('Set damage to 0: ' + edid + ' (' + formID + ')');
end;

//===========================================================================
// Finalize
function Finalize: integer;
begin
  Result := 0;
  
  AddMessage('');
  AddMessage('============================================');
  AddMessage('Done!');
  AddMessage('Updated ' + IntToStr(UpdatedCount) + ' weapon(s)');
  AddMessage('============================================');
end;

end.
