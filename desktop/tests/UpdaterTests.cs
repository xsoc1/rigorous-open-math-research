// Offline Windows regressions. The text files exercise replace/rollback, not package acceptance.
using System;
using System.IO;
using System.Text;

static class UpdaterTests
{
	const string Digest = "sha256:ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";

	static void require(bool Condition)
	{
		if(!Condition) throw new Exception("unexpected updater result");
	}

	static void rejected(Action Check)
	{
		try { Check(); }
		catch(InvalidDataException) { return; }
		throw new Exception("unsafe operation was accepted");
	}

	static void check_release()
	{
		require(Updater.upgrade("0.9.9","0.10.0",3,Digest)==new Version(0,10,0));
		foreach(var Next in new[]{"0.9.9","0.9.8","0.10.0-rc1","0.10.0.0","1.0.0/other"})
			rejected(() => Updater.upgrade("0.9.9",Next,3,Digest));
		rejected(() => Updater.upgrade("0.9.9","0.10.0",3,""));
		require(Updater.asset_host(new Uri("https://release-assets.githubusercontent.com/file")));
		foreach(var Url in new[]{"http://release-assets.githubusercontent.com/file","https://release-assets.githubusercontent.com.example.com/",
			"https://user@release-assets.githubusercontent.com/","https://release-assets.githubusercontent.com:8443/"})
			require(!Updater.asset_host(new Uri(Url)));
		Updater.verify(new MemoryStream(Encoding.ASCII.GetBytes("abc")),3,Digest);
		foreach(var Body in new[]{"ab","abd","abcd"})
			rejected(() => Updater.verify(new MemoryStream(Encoding.ASCII.GetBytes(Body)),3,Digest));
	}

	static void check_files(string Root)
	{
		string Entry = Path.Combine(Root,"原入口 1.txt");
		string Stage = Entry+".tmp", Backup = Entry+".bak";
		File.WriteAllText(Entry,"old");
		File.WriteAllText(Stage,"new");
		using(var Locked = File.OpenRead(Entry))
		{
			try
			{
				Updater.replace(Entry,Stage,Backup,delegate { throw new Exception("handoff while locked"); });
				throw new Exception("replace should have failed");
			}
			catch(IOException) {}
		}
		require(File.ReadAllText(Entry)=="old" && !File.Exists(Backup));
		rejected(() => Updater.replace(Entry,Stage,Backup,delegate {
			require(File.ReadAllText(Backup)=="old" && File.ReadAllText(Entry)=="new");
			throw new IOException("restart failed");
		}));
		require(File.ReadAllText(Entry)=="old" && File.ReadAllText(Stage)=="new");
		Updater.replace(Entry,Stage,Backup,delegate { require(File.ReadAllText(Backup)=="old"); });
		require(File.ReadAllText(Entry)=="new" && !File.Exists(Stage) && !File.Exists(Backup));
	}

	static int Main(string[] Args)
	{
		try
		{
			check_release();
			check_files(Args[0]);
			return 0;
		}
		catch(Exception Error)
		{
			Console.Error.WriteLine(Error);
			return 1;
		}
	}
}
