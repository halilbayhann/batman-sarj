' Gorev Zamanlayici bunu calistirir: PC-Fiyat-Gonder.bat'i pencere acmadan (/sessiz) calistirir,
' ciktiyi toplayici\yerel\pc-gonder-son.log dosyasina yazar ve bat'in cikis kodunu geri verir.
Set k = CreateObject("WScript.Shell")
Set fs = CreateObject("Scripting.FileSystemObject")
d = fs.GetParentFolderName(WScript.ScriptFullName)
komut = "cmd /c """"" & d & "\PC-Fiyat-Gonder.bat"" /sessiz > """ & d & "\toplayici\yerel\pc-gonder-son.log"" 2>&1"""
WScript.Quit k.Run(komut, 0, True)
