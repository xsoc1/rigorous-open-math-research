// A GUI launcher, not an installer. The same executable also serves piped CLI calls.
using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Windows.Forms;

[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]
[assembly: AssemblyTitle("MathDesk")]
[assembly: AssemblyDescription("数学研究台 · 仅供个人研究学习使用")]
[assembly: AssemblyProduct("MathDesk")]
[assembly: AssemblyVersion("0.9.11.0")]

static class Launcher
{
	[DllImport("kernel32.dll")]
	static extern bool AttachConsole(uint id);
	[DllImport("kernel32.dll")]
	static extern IntPtr GetStdHandle(int id);

	// Quote for CommandLineToArgvW. No shell interprets project names or arguments.
	static string quote(string text)
	{
		return "\"" + Regex.Replace(text, @"(\\*)(""|$)", m =>
			new string('\\', 2*m.Groups[1].Length) + (m.Groups[2].Length==0 ? "" : "\\\"")) + "\"";
	}

	static string unpack()
	{
		var assembly = Assembly.GetExecutingAssembly();
		var version = assembly.GetName().Version.ToString(3);
		var id = assembly.ManifestModule.ModuleVersionId.ToString("N").Substring(0,12);
		var local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData, Environment.SpecialFolderOption.Create);
		if(String.IsNullOrWhiteSpace(local) || !Path.IsPathRooted(local))
			throw new IOException("找不到本机应用数据目录。");
		var root = Path.Combine(local, "MathDesk", "bin");
		var target = Path.Combine(root, version+"-"+id);
		if(File.Exists(Path.Combine(target,".ready")) && File.Exists(Path.Combine(target,"MathDesk.exe"))
			&& File.Exists(Path.Combine(target,"runtime","python.exe"))
			&& File.Exists(Path.Combine(target,"cli","mathdesk.py"))) return target;
		Directory.CreateDirectory(root);
		var stage = Path.Combine(root,"unpack-"+Guid.NewGuid().ToString("N").Substring(0,12));
		Directory.CreateDirectory(stage);
		try
		{
			using(var stream = assembly.GetManifestResourceStream("desk.zip"))
			using(var zip = new ZipArchive(stream,ZipArchiveMode.Read))
				zip.ExtractToDirectory(stage);
			File.WriteAllText(Path.Combine(stage,".ready"),version);
			try { Directory.Move(stage,target); }
			catch(IOException)
			{
				// Another first launch may have won the rename.
				if(!File.Exists(Path.Combine(target,".ready"))) throw;
			}
		}
		finally
		{
			if(Directory.Exists(stage) && Path.GetDirectoryName(Path.GetFullPath(stage))==root
				&& Path.GetFileName(stage).StartsWith("unpack-",StringComparison.Ordinal))
				Directory.Delete(stage,true);
		}
		return target;
	}

	[STAThread]
	static int Main(string[] args)
	{
		// A typo or a missing CLI flag must never pop up a window in an agent job.
		bool folder = args.Length==1 && Path.IsPathRooted(args[0]) && Directory.Exists(args[0]);
		bool cli = args.Length>0 && !folder;
		if(cli && GetStdHandle(-11)==IntPtr.Zero) AttachConsole(UInt32.MaxValue);
		try
		{
			string dir = unpack();
			if(cli && args[0]=="--plugin-root")
			{
				var text = System.Text.Encoding.UTF8.GetBytes(dir+Environment.NewLine);
				Console.OpenStandardOutput().Write(text,0,text.Length);
				return 0;
			}
			var start = new ProcessStartInfo();
			start.UseShellExecute=false;
			start.EnvironmentVariables["PATH"] += ";" + Path.Combine(dir,"git","cmd");
			if(!cli)
			{
				// The tray process outlives this launcher. Only this first entry is updatable.
				start.EnvironmentVariables["MATHDESK_ENTRY"] = Assembly.GetExecutingAssembly().Location;
				start.FileName=Path.Combine(dir,"MathDesk.exe");
				start.Arguments=String.Join(" ",args.Select(quote));
				start.WorkingDirectory=dir;
				Process.Start(start);
				return 0;
			}
			start.FileName=Path.Combine(dir,"runtime","python.exe");
			start.Arguments="-I -B -X utf8 "+quote(Path.Combine(dir,"cli","mathdesk.py"))
				+" "+String.Join(" ",args.Skip(args[0]=="--cli"?1:0).Select(quote));
			start.CreateNoWindow=true;
			start.RedirectStandardOutput=start.RedirectStandardError=true;
			using(var child = Process.Start(start))
			{
				var output = child.StandardOutput.BaseStream.CopyToAsync(Console.OpenStandardOutput());
				var errors = child.StandardError.BaseStream.CopyToAsync(Console.OpenStandardError());
				child.WaitForExit();
				System.Threading.Tasks.Task.WaitAll(output,errors);
				return child.ExitCode;
			}
		}
		catch(Exception error)
		{
			if(cli) Console.Error.WriteLine(error.Message);
			else if(String.IsNullOrEmpty(Environment.GetEnvironmentVariable("MATHDESK_RESTART")))
				MessageBox.Show(error.Message,"MathDesk · 启动失败",MessageBoxButtons.OK,MessageBoxIcon.Error);
			return 1;
		}
	}
}
