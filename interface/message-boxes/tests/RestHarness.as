package
{
	import flash.external.ExternalInterface;
	import flash.geom.ColorTransform;

	// Plays the game's part for the sleep and wait screen.
	public class RestHarness extends SleepWaitMenu
	{
		public function RestHarness()
		{
			super();
			Menu_mc.transform.colorTransform = new ColorTransform(18 / 255, 1, 21 / 255);
			Menu_mc.BGSCodeObj.Accept = function():void { ExternalInterface.call("answered", "accept " + Menu_mc.hours); };
			Menu_mc.BGSCodeObj.Cancel = function():void { ExternalInterface.call("answered", "cancel"); };
			ExternalInterface.addCallback("open", function(a_sleep:Boolean, a_time:String, a_hours:int):void {
				Menu_mc.SetWaiting(false);
				Menu_mc.hours = a_hours;
				Menu_mc.SetSleeping(a_sleep);
				Menu_mc.SetCurrentTime(a_time);
			});
			ExternalInterface.addCallback("wait", function(a_time:String):void {
				Menu_mc.SetWaiting(true);
				Menu_mc.ModifyHours(-1);
				Menu_mc.SetCurrentTime(a_time);
			});
			ExternalInterface.addCallback("trigger", function(a_name:String):void { Menu_mc.ProcessUserEvent(a_name, false); });
			ExternalInterface.addCallback("hours", function():int { return Menu_mc.hours; });
			ExternalInterface.addCallback("cut", function():Boolean { return !Menu_mc.ButtonHintBar_mc.getBounds(stage).containsRect(back.getChildAt(1).getBounds(stage)); });
			ExternalInterface.call("ready");
		}
	}
}
