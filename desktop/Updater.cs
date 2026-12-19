// Short-lived, unelevated child of the tray host. No paths or URLs in the IPC protocol.
using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.IO.Pipes;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;

[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]

static class Updater
{
	const string Releases = "https://github.com/xsoc1/rigorous-open-math-research/releases/download/mathdesk-v";
	const int MiB = 1024*1024;

	internal static Version upgrade(string Current, string Next, int Size, string Digest)
	{
		Version From, To;
		if(!Version.TryParse(Current,out From) || !Version.TryParse(Next,out To) ||
			To.ToString()!=Next || To.Build<0 || To.Revision!=-1 || To<=From)
			throw new InvalidDataException("只能安装比当前版本更新的正式版，请重新检查。");
		if(Size<=0 || Size>256*MiB || !Regex.IsMatch(Digest,@"\Asha256:[a-f0-9]{64}\z"))
			throw new InvalidDataException("无法核实安装包的大小或 SHA-256，请查看发布页。");
		return To;
	}

	internal static bool asset_host(Uri Address)
	{
		return Address.IsAbsoluteUri && Address.Scheme=="https" && Address.IsDefaultPort &&
			Address.UserInfo.Length==0 && Address.Host=="release-assets.githubusercontent.com";
	}

	static HttpWebResponse request(Uri Address)
	{
		var Request = (HttpWebRequest)WebRequest.Create(Address);
		Request.AllowAutoRedirect=false;
		Request.UserAgent="MathDesk";
		Request.Timeout=20000;
		Request.ReadWriteTimeout=30000;
		return (HttpWebResponse)Request.GetResponse();
	}

	static HttpWebResponse open_asset(Version Next)
	{
		var First = request(new Uri(Releases+Next+"/MathDesk.exe"));
		if(First.StatusCode==HttpStatusCode.OK) return First;
		using(First)
		{
			Uri Address;
			if((First.StatusCode!=HttpStatusCode.Redirect && First.StatusCode!=HttpStatusCode.TemporaryRedirect) ||
				!Uri.TryCreate(First.Headers["Location"],UriKind.Absolute,out Address) || !asset_host(Address))
				throw new InvalidDataException("下载未指向 GitHub 官方发布文件，已停止更新。");
			return request(Address);
		}
	}

	internal static void download(Version Next, int Size, Stream Output)
	{
		using(var Response = open_asset(Next))
		{
			if(Response.StatusCode!=HttpStatusCode.OK || (Response.ContentLength>=0 && Response.ContentLength!=Size))
				throw new InvalidDataException("下载大小与发布记录不符，请重新检查。");
			var Buffer = new byte[128*1024];
			var Timer = Stopwatch.StartNew();
			using(var Input = Response.GetResponseStream())
			{
				int Read, Total=0;
				while(true)
				{
					try { Read=Input.Read(Buffer,0,Buffer.Length); }
					catch(IOException Error) { throw new WebException("下载中断",Error); }
					if(Read==0) break;
					if(Timer.Elapsed.TotalMinutes>10) throw new WebException("下载超时");
					if(Total+Read>Size) throw new InvalidDataException("安装包超出发布大小，已停止更新。");
					Output.Write(Buffer,0,Read);
					Total+=Read;
					if(Total/MiB!=(Total-Read)/MiB || Total==Size) Console.WriteLine(Total);
				}
				if(Total!=Size) throw new InvalidDataException("下载不完整，请检查网络后重试。");
			}
		}
	}

	internal static void verify(Stream Input, int Size, string Digest)
	{
		using(var Hash = SHA256.Create())
		{
			if(Input.Length!=Size || "sha256:"+BitConverter.ToString(Hash.ComputeHash(Input)).Replace("-","").ToLowerInvariant()!=Digest)
				throw new InvalidDataException("安装包未通过 GitHub SHA-256 校验，已停止更新。");
		}
	}

	// Read the managed metadata and embedded archive without executing the file
	// or holding a CLR image lock on the path that must be replaced.
	internal static string bundle(byte[] Bytes, Version Expected)
	{
		var AssemblyInfo = Assembly.ReflectionOnlyLoad(Bytes);
		var Name = AssemblyInfo.GetName();
		if(Name.Version.ToString()!=Expected+".0" || Name.ProcessorArchitecture!=ProcessorArchitecture.Amd64)
			throw new InvalidDataException("单文件程序的版本或架构不符，请重新检查。");
		using(var Payload = AssemblyInfo.GetManifestResourceStream("desk.zip"))
		{
			if(Payload==null) throw new InvalidDataException("不是 MathDesk 单文件程序。");
			using(var Zip = new ZipArchive(Payload,ZipArchiveMode.Read))
				foreach(var FileName in new[]{"MathDesk.exe","runtime/python.exe","core/desk.py"})
					if(Zip.GetEntry(FileName)==null) throw new InvalidDataException("MathDesk 安装包缺少必要文件。");
		}
		return Expected+"-"+AssemblyInfo.ManifestModule.ModuleVersionId.ToString("N").Substring(0,12);
	}

	static string entry_path(string Base)
	{
		string Entry = Environment.GetEnvironmentVariable("MATHDESK_ENTRY");
		if(String.IsNullOrWhiteSpace(Entry) || !Path.IsPathRooted(Entry) || Path.GetFullPath(Entry)!=Entry ||
			Entry.StartsWith(@"\\") || !Entry.EndsWith(".exe",StringComparison.OrdinalIgnoreCase) ||
			!File.Exists(Entry) || (File.GetAttributes(Entry)&(FileAttributes.ReparsePoint|FileAttributes.ReadOnly))!=0 ||
			String.Equals(Entry,Path.Combine(Base,"MathDesk.exe"),StringComparison.OrdinalIgnoreCase))
			throw new InvalidDataException("找不到本次启动的可写单文件程序。请从原 EXE 重开或手动更新。");
		return Entry;
	}

	internal static void check_entry(string Entry, string Base, Version Current)
	{
		if(FileVersionInfo.GetVersionInfo(Entry).ProductName!="MathDesk" ||
			bundle(File.ReadAllBytes(Entry),Current)!=new DirectoryInfo(Base).Name)
			throw new InvalidDataException("原 EXE 已更换，已停止更新。请从原 EXE 重开或手动更新。");
	}

	static void restart(string Entry, Version Next)
	{
		var Token = Guid.NewGuid().ToString("N");
		var Start = new ProcessStartInfo(Entry) { UseShellExecute=false, WorkingDirectory=Path.GetDirectoryName(Entry) };
		Start.EnvironmentVariables["MATHDESK_RESTART"]=Token;
		// Do not carry each old bundle's MinGit forward in PATH.
		var Tail = ";"+Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"git","cmd");
		var Search = Start.EnvironmentVariables["PATH"];
		if(Search.EndsWith(Tail,StringComparison.OrdinalIgnoreCase))
			Start.EnvironmentVariables["PATH"]=Search.Substring(0,Search.Length-Tail.Length);

		// The outer launcher normally exits immediately. Only the new host can
		// acknowledge its own version after opening the workspace and loading the UI.
		using(var Pipe = new NamedPipeServerStream("MathDesk-"+Token+"-"+Next,PipeDirection.In,1,
			PipeTransmissionMode.Byte,PipeOptions.Asynchronous))
		{
			var Ready = Pipe.BeginWaitForConnection(null,null);
			using(var Launcher = Process.Start(Start))
			{
				if(!Launcher.WaitForExit(90000) || Launcher.ExitCode!=0 || !Ready.AsyncWaitHandle.WaitOne(45000))
					throw new IOException("未收到新版工作台的启动确认。");
			}
			Pipe.EndWaitForConnection(Ready);
		}
	}

	static void discard(string FileName)
	{
		try { File.Delete(FileName); }
		catch(IOException) {}
		catch(UnauthorizedAccessException) {}
	}

	internal static void replace(string Entry, string Stage, string Backup, Action Handoff)
	{
		// The launcher has already exited. Swap while the old host can still
		// report a sharing violation or permission failure in its own window.
		bool Swapped=false;
		try
		{
			File.Replace(Stage,Entry,Backup);
			Swapped=true;
			Handoff();
		}
		catch(Exception Error)
		{
			// ReplaceFileW can leave the original under its backup name on failure.
			try
			{
				if(!File.Exists(Entry) && File.Exists(Backup)) File.Move(Backup,Entry);
				else if(Swapped) File.Replace(Backup,Entry,Stage);
			}
			catch(Exception Restore)
			{
				throw new InvalidDataException("未能自动恢复。请完全退出后，将旧版 "+Backup+" 改回 "+Entry+"。\n"+Restore.Message);
			}
			if(Swapped) throw new InvalidDataException("更新未完成，已恢复原版 "+Entry+"。如已退出，请重新打开。\n"+Error.Message);
			throw;
		}
		discard(Backup);
	}

	static void install(Process Host, Version Current, Version Next, int Size, string Digest, Action Exit)
	{
		string Base = AppDomain.CurrentDomain.BaseDirectory;
		string Entry = entry_path(Base);
		if(!String.Equals(Host.MainModule.FileName,Path.Combine(Base,"MathDesk.exe"),StringComparison.OrdinalIgnoreCase))
			throw new InvalidDataException("无法确认正在使用的 MathDesk 实例。");
		// Pin the process handle before signalling the tray (never poll or kill by name).
		var Handle = Host.Handle;
		string Prefix = Entry+"."+Guid.NewGuid().ToString("N");
		string Stage = Prefix+".tmp", Backup = Prefix+".bak";
		bool Created=false;
		try
		{
			using(var Original = File.Open(Entry,FileMode.Open,FileAccess.Read,FileShare.Read))
			{
				check_entry(Entry,Base,Current);
				using(var Output = new FileStream(Stage,FileMode.CreateNew,FileAccess.Write,FileShare.None))
				{
					Created=true;
					Console.WriteLine(0);
					download(Next,Size,Output);
					Output.Flush(true);
				}
				Console.WriteLine("verify");
				using(var Candidate = File.OpenRead(Stage))
				{
					verify(Candidate,Size,Digest);
					bundle(File.ReadAllBytes(Stage),Next);
					if(FileVersionInfo.GetVersionInfo(Stage).ProductName!="MathDesk")
						throw new InvalidDataException("下载文件不是 MathDesk。");
				}
			}
			if(Host.HasExited) return;
			replace(Entry,Stage,Backup,delegate {
				// ReplaceFile requires closing the staging handle. Bind the actual
				// executable to the same digest and deny writes/deletes through launch.
				using(var Installed = File.OpenRead(Entry))
				{
					verify(Installed,Size,Digest);
					Console.WriteLine("ready");
					var Reply = Task.Run(() => Console.ReadLine());
					if(!Reply.Wait(15000) || Reply.Result!="exit") throw new IOException("未确认退出。");
					Exit();
					if(!Host.WaitForExit(30000)) throw new IOException("旧版仍在运行，请从托盘完全退出后重试。");
					restart(Entry,Next);
				}
			});
		}
		finally
		{
			if(Created) discard(Stage);
		}
	}

	static int Main(string[] Args)
	{
		Console.OutputEncoding=new UTF8Encoding(false);
		bool Exiting=false;
		try
		{
			if(Args.Length!=5) return 1;
			int Size = Int32.Parse(Args[3]);
			var Next = upgrade(Args[1],Args[2],Size,Args[4]);
			using(var Host = Process.GetProcessById(Int32.Parse(Args[0])))
				install(Host,Version.Parse(Args[1]),Next,Size,Args[4],delegate { Exiting=true; });
			return 0;
		}
		catch(Exception Error)
		{
			string Message = Error is InvalidDataException ? Error.Message :
				Error is WebException ? "无法从 GitHub 下载新版，请检查网络或稍后重试。" :
				Error is BadImageFormatException ? "安装包损坏或不是 MathDesk 单文件程序。" :
				"更新失败，请检查磁盘空间、目录写入权限和文件占用。"+Error.Message;
			if(Exiting) MessageBox.Show(Message,"MathDesk · 更新未完成",MessageBoxButtons.OK,MessageBoxIcon.Warning);
			else Console.WriteLine("error:"+Message.Replace("\r","").Replace("\n"," "));
			return 1;
		}
	}
}
