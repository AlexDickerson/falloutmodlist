package
{
	import flash.utils.getTimer;

	// Tells a key pressed on this screen from one held since before it opened. The game keeps sending "key down" while a
	// key is held, so a key that is down in the first moment is left alone until it has been let go.
	public class Fresh
	{
		private static const MOMENT:int = 600;		// ms: longer than the usual wait before a held key repeats

		private var opened:int;
		private var held:Object;
		private var pressed:uint;

		public function Fresh() { open(); }

		public function open():void
		{
			opened = getTimer();
			held = {};
			pressed = 0;
		}

		public function down(a_key:uint):void
		{
			if (getTimer() - opened < MOMENT) {
				held[a_key] = true;
			}
			if (!held[a_key]) {
				pressed = a_key;
			}
		}

		// Whether letting go of it counts as a press.
		public function up(a_key:uint):Boolean
		{
			delete held[a_key];
			var counts:Boolean = pressed == a_key;
			if (counts) {
				pressed = 0;
			}
			return counts;
		}
	}
}
