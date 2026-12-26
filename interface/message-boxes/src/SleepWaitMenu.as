package
{
	// The file the game loads as Interface\SleepWaitMenu.swf.
	public class SleepWaitMenu extends Screen
	{
		public function SleepWaitMenu()
		{
			super(new Rest());
			Rest(Menu_mc).draw(back, front);
		}
	}
}
