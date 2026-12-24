{
  Normalize ZOOM Record Values
  
  This script normalizes ZOOM record values for selected weapons to help them
  appear in roughly the same screen position when aiming down sights.
  
  Based on ZoomData structure from https://falloutck.uesp.net/wiki/ZoomData
  
  Key fields to normalize:
  - Overlay Offset X/Y: Position of the weapon overlay
  - Camera Offset X/Y/Z: Camera position relative to weapon
  - FOV: Field of view when zoomed
}
unit NormalizeZoomData;

var
  targetOffsetX: Float;
  targetOffsetY: Float;
  targetCameraX: Float;
  targetCameraY: Float;
  targetCameraZ: Float;
  targetFOV: Float;
  processedCount: Integer;

function Initialize: integer;
begin
  Result := 0;
  processedCount := 0;
  
  // Default normalized values (adjust these based on your needs)
  targetOffsetX := 0.0;
  targetOffsetY := 0.0;
  targetCameraX := 0.0;
  targetCameraY := -10.0;  // Typical camera distance
  targetCameraZ := 0.0;
  targetFOV := 40.0;  // Standard zoom FOV
  
  AddMessage('=== ZOOM Data Normalization ===');
  AddMessage('Target Overlay Offset X: ' + FloatToStr(targetOffsetX));
  AddMessage('Target Overlay Offset Y: ' + FloatToStr(targetOffsetY));
  AddMessage('Target Camera Offset X: ' + FloatToStr(targetCameraX));
  AddMessage('Target Camera Offset Y: ' + FloatToStr(targetCameraY));
  AddMessage('Target Camera Offset Z: ' + FloatToStr(targetCameraZ));
  AddMessage('Target FOV: ' + FloatToStr(targetFOV));
  AddMessage('');
end;

function Process(e: IInterface): integer;
var
  zoomEditorID: string;
  cameraOffsetX: IInterface;
  cameraOffsetY: IInterface;
  cameraOffsetZ: IInterface;
  overlayOffsetX: IInterface;
  overlayOffsetY: IInterface;
  fovElement: IInterface;
  dataElement: IInterface;
begin
  Result := 0;
  
  // Only process ZOOM records
  if Signature(e) <> 'ZOOM' then
    Exit;
  
  zoomEditorID := EditorID(e);
  AddMessage('Processing: ' + zoomEditorID);
  
  try
    // Get the data element (GNAM - Data)
    dataElement := ElementByName(e, 'GNAM - Data');
    if not Assigned(dataElement) then begin
      AddMessage('  ERROR: No GNAM - Data element found');
      Exit;
    end;
    
    // Get and update Camera Offset X
    cameraOffsetX := ElementByPath(e, 'GNAM - Data\Camera Offset\X');
    if Assigned(cameraOffsetX) then
      SetEditValue(cameraOffsetX, FloatToStr(targetCameraX));
    
    // Get and update Camera Offset Y
    cameraOffsetY := ElementByPath(e, 'GNAM - Data\Camera Offset\Y');
    if Assigned(cameraOffsetY) then
      SetEditValue(cameraOffsetY, FloatToStr(targetCameraY));
    
    // Get and update Camera Offset Z
    cameraOffsetZ := ElementByPath(e, 'GNAM - Data\Camera Offset\Z');
    if Assigned(cameraOffsetZ) then
      SetEditValue(cameraOffsetZ, FloatToStr(targetCameraZ));
    
    // Get and update Overlay Offset X
    overlayOffsetX := ElementByPath(e, 'GNAM - Data\Overlay Offset\X');
    if Assigned(overlayOffsetX) then
      SetEditValue(overlayOffsetX, FloatToStr(targetOffsetX));
    
    // Get and update Overlay Offset Y
    overlayOffsetY := ElementByPath(e, 'GNAM - Data\Overlay Offset\Y');
    if Assigned(overlayOffsetY) then
      SetEditValue(overlayOffsetY, FloatToStr(targetOffsetY));
    
    // Get and update FOV
    fovElement := ElementByPath(e, 'GNAM - Data\FOV');
    if Assigned(fovElement) then
      SetEditValue(fovElement, FloatToStr(targetFOV));
    
    AddMessage('  Updated: Camera(' + FloatToStr(targetCameraX) + ', ' + FloatToStr(targetCameraY) + ', ' + FloatToStr(targetCameraZ) + ') Overlay(' + FloatToStr(targetOffsetX) + ', ' + FloatToStr(targetOffsetY) + ') FOV(' + FloatToStr(targetFOV) + ')');
    
    Inc(processedCount);
  except
    on Ex: Exception do
      AddMessage('  ERROR: ' + Ex.Message);
  end;
end;

function Finalize: integer;
begin
  Result := 0;
  AddMessage('');
  AddMessage('=== Normalization Complete ===');
  AddMessage('Processed ' + IntToStr(processedCount) + ' weapons.');
end;

end.
