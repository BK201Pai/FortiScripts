# SCEP-ClusterSANDNS.tcl
#
# Build the SCEP certificate request for an HA cluster: the serial number of
# every member becomes a DNS SAN entry, so the FGFM tunnel stays valid whichever
# unit FortiManager happens to reach.
#
# The \n separators are required because of the FortiManager 70 character limit
# for TCL scripts:
# https://community.fortinet.com/fortimanager-27/technical-tip-overcoming-fortimanager-70-character-limit-for-tcl-scripts-211132
#
# Field reference:
# https://community.fortinet.com/fortigate-3/technical-tip-fortigate-certificate-enrollment-using-scep-with-a-specific-source-ip-176971
#
# Fill in every parameter below; no field of the certificate command can be
# skipped.

set CERTNAME	"<CERTNAME>"
set KEYSIZE	"<KEYSIZE>"
set COUNTRY	"<Country>"
set STATE	"<State/Province>"
set CITY	"<City>"
set ORG		"<Org>"
set OU		"<OU>"
set ADMMAIL	"<ADMMAIL>"
set SCEPURL	"<SCEPURL>"
set PASS	"<PASS>"

# Leave SRCIP empty to omit the source IP, otherwise prefix the address with a
# space (" 10.0.0.1") so the command gains exactly one more argument.
set SRCIP	""

foreach required {CERTNAME KEYSIZE COUNTRY STATE CITY ORG OU ADMMAIL SCEPURL PASS} {
	if {[string index [set $required] 0] eq "<"} {
		error "parameter $required is still set to its placeholder"
	}
}

# Get hostname to be used in Certificate CN
set hostname ""
set sysstat [exec "get system status\n" "# " 15]
set linelist [split $sysstat \n]
foreach line $linelist {
	if {![regexp {([^:]+):(.*)} $line dummy key value]} continue
	switch -regexp -- $key {
		Hostname {
			set hostname [string trim $value]
		}
	}
}
if {[string length $hostname] == 0} {
	error "could not read the hostname from 'get system status'"
}

set HaCluster [exec "get system ha status\n" "# " 15]
set MemberList {}
set SerialList {}
set linelist [split $HaCluster \n]
foreach line $linelist {
	if {![regexp {(.*HA cluster index.*)} $line found]} continue
	lappend MemberList $found
}
foreach member $MemberList {
	set Serials [split $member ","]
	if {[llength $Serials] < 2} continue
	set CleanSerial [string map {" " ""} [lindex $Serials 1]]
	lappend SerialList "DNS:${CleanSerial},\\\n"
}

# A standalone FortiGate has no HA cluster, so fall back to its own serial
# instead of failing on an undefined SerialList
if {[llength $SerialList] == 0} {
	if {[regexp {Serial-Number:[ \t]*([^ \t\r]+)} $sysstat dummy serial]} {
		lappend SerialList "DNS:${serial},\\\n"
	}
}
if {[llength $SerialList] == 0} {
	error "no serial number found in the HA status nor in the system status"
}

# The last SAN entry must lose its trailing comma, FortiManager rejects it otherwise
set lastelement [lindex $SerialList end]
set CleanedLast [string map {"," ""} $lastelement]
set SerialList [lreplace $SerialList end end $CleanedLast]

#Sanitize and format each SN in the cluster to have its own SAN DNS required by FGFM protocol
set Lista [join $SerialList ""]

set scep [exec "execute vpn certificate local generate\\\n rsa $CERTNAME $KEYSIZE\\\n $hostname $COUNTRY $STATE\\\n $CITY $ORG $OU\\\n \"$ADMMAIL\"\\\n $Lista $SCEPURL\\\n $PASS$SRCIP\n" "# " 15]
puts $scep
