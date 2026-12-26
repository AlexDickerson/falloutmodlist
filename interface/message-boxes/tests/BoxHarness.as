package
{
	import flash.external.ExternalInterface;
	import flash.geom.ColorTransform;
	import flash.geom.Rectangle;

	// Plays the game's part, for the test in a browser: the same calls in the same order as MessageBoxMenu::ShowMessage.
	public class BoxHarness extends MessageBoxMenu
	{
		private var queue:Array = [];
		public function BoxHarness()
		{
			super();
			Menu_mc.transform.colorTransform = new ColorTransform(18 / 255, 1, 21 / 255);
			Menu_mc.BGSCodeObj.onButtonPress = function(i:uint):void {
				ExternalInterface.call("answered", i);
				next();
			};
			Menu_mc.BGSCodeObj.PlayFocusSound = function():void {};
			ExternalInterface.addCallback("queue", function(a:Array):void { queue = a; next(); });
			// What the game would cut off: everything outside the visible one of the two clips
			ExternalInterface.addCallback("cut", function():Boolean {
				var shown:Rectangle = Menu_mc.BGRect_mc.getBounds(stage);
				return !shown.containsRect(back.getBounds(stage)) && back.numChildren + back.width > 0;
			});
			ExternalInterface.call("ready");
		}
		private function next():void
		{
			if (queue.length == 0) { Menu_mc.visible = back.visible = front.visible = false; return; }
			var m:Object = queue.shift();
			Menu_mc.bodyText = m.body;
			var list:Array = Menu_mc.buttonArray;
			list.splice(0, list.length);
			for (var i:int = 0; i < m.buttons.length; i++) {
				// An answer whose text can't be read makes the drawing fail, as a test of the plain box.
				if (m.buttons[i] != "") { list.push({ text: m.broken ? new Broken() : m.buttons[i], buttonIndex: i }); }
			}
			Menu_mc.menuMode = false;
			Menu_mc.InvalidateMenu();
		}
	}
}
class Broken
{
	private static var asked:int = 0;
	public function toString():String
	{
		if (asked++ < 1) { throw new Error("test"); }
		return "still readable";
	}
}
