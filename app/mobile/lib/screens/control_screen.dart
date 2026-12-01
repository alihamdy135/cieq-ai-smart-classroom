import 'package:flutter/material.dart';

class ControlScreen extends StatefulWidget {
  const ControlScreen({super.key,required this.online,required this.busy,required this.notice,required this.onSend});
  final bool online,busy;final String? notice;final Future<void> Function(Map<String,dynamic>) onSend;
  @override
  State<ControlScreen> createState()=>_ControlScreenState();
}

class _ControlScreenState extends State<ControlScreen>{
  double fan=0,warm=0,cool=0;bool muted=false;
  @override
  Widget build(BuildContext context)=>ListView(padding:const EdgeInsets.fromLTRB(18,10,18,28),children:[
    Text('Device controls',style:Theme.of(context).textTheme.headlineMedium),
    const SizedBox(height:5),const Text('Send target settings to the Raspberry Pi. Local automatic control should continue when the cloud is offline.',style:TextStyle(color:Colors.white54,fontSize:11,height:1.5)),
    const SizedBox(height:15),
    _Panel(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      _SliderControl(title:'Fan target',value:fan,icon:Icons.air,color:const Color(0xFF91A6FF),suffix:'%',onChanged:(v)=>setState(()=>fan=v)),
      const Divider(color:Color(0xFF303741),height:24),
      _SliderControl(title:'Warm LED strip',value:warm,icon:Icons.light_mode_outlined,color:const Color(0xFFF6BC74),suffix:'%',onChanged:(v)=>setState(()=>warm=v)),
      const Divider(color:Color(0xFF303741),height:24),
      _SliderControl(title:'Cool LED strip',value:cool,icon:Icons.light_outlined,color:const Color(0xFF91A6FF),suffix:'%',onChanged:(v)=>setState(()=>cool=v)),
      const Divider(color:Color(0xFF303741),height:24),
      SwitchListTile(contentPadding:EdgeInsets.zero,title:const Text('Mute corner buzzers',style:TextStyle(fontSize:12,fontWeight:FontWeight.w700)),subtitle:const Text('The Pi should keep noise detection active when muted.',style:TextStyle(color:Colors.white38,fontSize:10)),value:muted,activeColor:const Color(0xFFFF777A),onChanged:(v)=>setState(()=>muted=v)),
      const SizedBox(height:12),
      SizedBox(width:double.infinity,child:FilledButton.icon(onPressed:widget.busy?null:()=>widget.onSend({'roomId':'classroom-01','fanPercent':fan.round(),'warmLedPercent':warm.round(),'coolLedPercent':cool.round(),'muteBuzzers':muted}),icon:widget.busy?const SizedBox(width:16,height:16,child:CircularProgressIndicator(strokeWidth:2)):const Icon(Icons.send_rounded,size:16),label:Text(widget.busy?'Sending…':'Send settings to Raspberry Pi'),style:FilledButton.styleFrom(backgroundColor:const Color(0xFFEF626A),foregroundColor:Colors.white,padding:const EdgeInsets.symmetric(vertical:15)))),
      if(widget.notice!=null)Padding(padding:const EdgeInsets.only(top:10),child:Text(widget.notice!,style:TextStyle(color:widget.notice!.startsWith('Not sent')?const Color(0xFFF6BC74):const Color(0xFF70D3BC),fontSize:11))),
    ])),
    const SizedBox(height:14),
    _Panel(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[const Text('Hardware note',style:TextStyle(fontWeight:FontWeight.w700,fontSize:13)),const SizedBox(height:8),const Text('The current 4-channel relay board can switch loads on or off. Smooth fan-speed control and LED dimming need suitable MOSFET/PWM drivers and separate rated supplies. Until those drivers are installed, the Pi agent must quantize these percentages to safe on/off states.',style:TextStyle(color:Colors.white60,fontSize:11,height:1.55)),const SizedBox(height:10),Row(children:[Icon(widget.online?Icons.cloud_done_outlined:Icons.cloud_off_outlined,color:widget.online?const Color(0xFF70D3BC):const Color(0xFFF6BC74),size:16),const SizedBox(width:7),Text(widget.online?'Cloud API reachable':'Cloud API offline',style:TextStyle(color:widget.online?const Color(0xFF70D3BC):const Color(0xFFF6BC74),fontSize:10,fontWeight:FontWeight.w700))])]))
  ]);
}

class _Panel extends StatelessWidget {const _Panel({required this.child});final Widget child;@override Widget build(BuildContext context)=>Container(padding:const EdgeInsets.all(17),decoration:BoxDecoration(color:const Color(0xFF191F28),borderRadius:BorderRadius.circular(18),border:Border.all(color:Colors.white.withValues(alpha:.035))),child:child);}

class _SliderControl extends StatelessWidget {
  const _SliderControl({required this.title,required this.value,required this.icon,required this.color,required this.suffix,required this.onChanged});final String title,suffix;final double value;final IconData icon;final Color color;final ValueChanged<double> onChanged;
  @override
  Widget build(BuildContext context)=>Column(children:[Row(children:[Icon(icon,color:color,size:18),const SizedBox(width:9),Expanded(child:Text(title,style:const TextStyle(fontSize:12,fontWeight:FontWeight.w700))),Text('${value.round()}$suffix',style:TextStyle(color:color,fontWeight:FontWeight.w800,fontSize:13))]),Slider(value:value,min:0,max:100,divisions:4,activeColor:color,inactiveColor:const Color(0xFF303741),onChanged:onChanged),const Row(mainAxisAlignment:MainAxisAlignment.spaceBetween,children:[Text('OFF',style:TextStyle(color:Colors.white38,fontSize:8)),Text('25',style:TextStyle(color:Colors.white38,fontSize:8)),Text('50',style:TextStyle(color:Colors.white38,fontSize:8)),Text('75',style:TextStyle(color:Colors.white38,fontSize:8)),Text('100%',style:TextStyle(color:Colors.white38,fontSize:8))])]);
}

