import 'package:flutter/material.dart';
import '../widgets/cieq_charts.dart';

class AnalyticsScreen extends StatelessWidget {
  const AnalyticsScreen({super.key, required this.analytics, required this.isDemo});
  final Map<String, dynamic> analytics;
  final bool isDemo;

  @override
  Widget build(BuildContext context) {
    final metricRoot = (analytics['metrics'] as Map?)?.cast<String, dynamic>() ?? {};
    final test = (metricRoot['test'] as Map?)?.cast<String, dynamic>() ?? {};
    final dataset = (analytics['dataset'] as Map?)?.cast<String, dynamic>() ?? {};
    final curve = (analytics['learning_curve'] as Map?)?.cast<String, dynamic>() ?? {};
    final metrics = [
      ('Accuracy', 'accuracy', coral), ('Macro precision', 'macro_precision', blue),
      ('Macro recall', 'macro_recall', amber), ('Macro F1', 'macro_f1', mint),
      ('Specificity', 'macro_specificity', const Color(0xFFD18DFF)),
      ('MCC', 'matthews_correlation', const Color(0xFF75CFEB)), ('Macro ROC-AUC', 'macro_roc_auc', const Color(0xFFE598A1)),
    ];
    final classRows = (dataset['classes'] as Map?)?.cast<String, dynamic>() ?? {};
    final featureImportance = (analytics['feature_importance'] as Map?)?.cast<String, dynamic>() ?? {};
    final roc = (test['roc'] as Map?)?.cast<String, dynamic>() ?? {};
    final warning = analytics['warning']?.toString() ?? 'Simulation results; replace with measured and labelled classroom data.';
    final fractions = _numbers(curve['train_fraction']);
    final train = _numbers(curve['train_accuracy']);
    final validation = _numbers(curve['validation_accuracy']);
    final cm = (analytics['confusion_matrix'] as List?) ?? const [];

    return ListView(padding: const EdgeInsets.fromLTRB(18, 10, 18, 28), children: [
      Text('Model analytics', style: Theme.of(context).textTheme.headlineMedium),
      const SizedBox(height: 5),
      Text('${analytics['algorithm'] ?? 'Random Forest'}  ·  Seed ${analytics['seed'] ?? 42}', style: const TextStyle(color: Colors.white54, fontSize: 11)),
      const SizedBox(height: 15),
      _WarningBox(text: warning),
      const SizedBox(height: 16),
      Wrap(spacing: 10, runSpacing: 10, children: metrics.map((m) => _MetricCard(label: m.$1, value: _number(test[m.$2]), color: m.$3)).toList()),
      const SizedBox(height: 16),
      LayoutBuilder(builder: (context, constraints) {
        final side=constraints.maxWidth>860;
        return Flex(direction: side?Axis.horizontal:Axis.vertical,crossAxisAlignment:CrossAxisAlignment.start,children:[
          _maybeExpand(side, _Panel(title:'Train / validation learning curve', subtitle:'Stratified 70 / 15 / 15 split; test data held out', child: Column(children:[
            SizedBox(height:205,child:LearningChart(fractions:fractions,train:train,validation:validation)),
            const Row(mainAxisAlignment:MainAxisAlignment.center,children:[_Legend(color:coral,label:'Train accuracy'),SizedBox(width:18),_Legend(color:blue,label:'Validation accuracy')]),
          ]))),
          if(side) const SizedBox(width:14) else const SizedBox(height:14),
          _maybeExpand(side, _Panel(title:'ROC curve', subtitle:'One-vs-rest curves on held-out test split', child: Column(children:[
            SizedBox(height:205,child:RocChart(curves:roc)),
            Wrap(alignment:WrapAlignment.center,spacing:14,children:[_RocLegend(label:'Good',color:coral,auc:_number((roc['Good'] as Map?)?['auc'])),_RocLegend(label:'Moderate',color:amber,auc:_number((roc['Moderate'] as Map?)?['auc'])),_RocLegend(label:'Poor',color:blue,auc:_number((roc['Poor'] as Map?)?['auc']))]),
          ]))),
        ]);
      }),
      const SizedBox(height:16),
      _Panel(title:'All seven metrics by training size',subtitle:'Validation-set scores as training examples increase',child:Column(children:[
        SizedBox(height:210,child:MetricCurvesChart(fractions:fractions,series:{
          'Accuracy':_numbers((analytics['metric_curves'] as Map?)?['accuracy']),
          'Precision':_numbers((analytics['metric_curves'] as Map?)?['macro_precision']),
          'Recall':_numbers((analytics['metric_curves'] as Map?)?['macro_recall']),
          'Macro F1':_numbers((analytics['metric_curves'] as Map?)?['macro_f1']),
          'Specificity':_numbers((analytics['metric_curves'] as Map?)?['macro_specificity']),
          'MCC':_numbers((analytics['metric_curves'] as Map?)?['matthews_correlation']),
          'ROC-AUC':_numbers((analytics['metric_curves'] as Map?)?['macro_roc_auc']),
        })),
        Wrap(alignment:WrapAlignment.center,spacing:12,runSpacing:7,children:[
          for(final item in [('Accuracy',coral),('Precision',blue),('Recall',amber),('Macro F1',mint),('Specificity',const Color(0xFFD18DFF)),('MCC',const Color(0xFF75CFEB)),('ROC-AUC',const Color(0xFFE598A1))]) _Legend(color:item.$2,label:item.$1),
        ]),
      ])),
      const SizedBox(height:16),
      LayoutBuilder(builder:(context,constraints){
        final side=constraints.maxWidth>860;
        return Flex(direction:side?Axis.horizontal:Axis.vertical,crossAxisAlignment:CrossAxisAlignment.start,children:[
          _maybeExpand(side,_Panel(title:'Test confusion matrix',subtitle:'Actual class by predicted class',child:_ConfusionMatrix(matrix:cm))),
          if(side) const SizedBox(width:14) else const SizedBox(height:14),
          _maybeExpand(side,_Panel(title:'Dataset & class counts',subtitle:'Simulated scenario dataset',child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
            Text('${dataset['rows'] ?? 0} rows  ·  ${dataset['source_type'] ?? 'simulation'}',style:const TextStyle(color:Colors.white54,fontSize:11)),
            const SizedBox(height:9),
            for(final entry in classRows.entries) MiniBar(label:entry.key,value:_number(entry.value),maxValue:_max(classRows.values.map(_number).toList()),color:_classColor(entry.key),suffix:' rows'),
            const SizedBox(height:9),const Text('Sensor columns',style:TextStyle(fontWeight:FontWeight.w700,fontSize:11)),
            const SizedBox(height:5),Text((dataset['features'] as List?)?.join(' · ') ?? '—',style:const TextStyle(color:Colors.white54,fontSize:10,height:1.5)),
          ]))),
        ]);
      }),
      const SizedBox(height:16),
      _Panel(title:'Feature importance',subtitle:'Average impurity reduction across selected trees',child:Column(children:[
        for(final entry in featureImportance.entries) MiniBar(label:_featureLabel(entry.key),value:_number(entry.value),maxValue:_max(featureImportance.values.map(_number).toList()),color:blue),
      ])),
      const SizedBox(height:14),
      _Panel(title:'Metric definitions',subtitle:'Multiclass scores use macro averaging unless stated',child:Column(children:[
        _EquationRow(name:'Accuracy',formula:'(correct predictions) / N'),
        _EquationRow(name:'Precision',formula:'TP / (TP + FP)'),
        _EquationRow(name:'Recall / sensitivity',formula:'TP / (TP + FN)'),
        _EquationRow(name:'F1 score',formula:'2 × (precision × recall) / (precision + recall)'),
        _EquationRow(name:'Specificity',formula:'TN / (TN + FP)'),
        _EquationRow(name:'Matthews correlation coefficient',formula:'(C·S − Σ(Pₖ·Tₖ)) / √((S²−ΣPₖ²)(S²−ΣTₖ²))'),
        _EquationRow(name:'ROC-AUC',formula:'Area under the one-vs-rest ROC curve'),
        const SizedBox(height:5),
        const Text('TP = true positive, FP = false positive, TN = true negative, FN = false negative. C = correct predictions, S = total samples, Pₖ = predicted count for class k, Tₖ = true count for class k.',style:TextStyle(color:Colors.white38,fontSize:10,height:1.5)),
      ])),
      if(isDemo) const Padding(padding:EdgeInsets.only(top:12),child:Text('These results belong to the simulated dataset only; they are not validated classroom performance.',style:TextStyle(color:Color(0xFFF6BC74),fontSize:10))),
    ]);
  }
}

class _MetricCard extends StatelessWidget {
  const _MetricCard({required this.label,required this.value,required this.color}); final String label;final double value;final Color color;
  @override
  Widget build(BuildContext context)=>Container(width:MediaQuery.sizeOf(context).width>950?145:((MediaQuery.sizeOf(context).width-52)/2),padding:const EdgeInsets.all(13),decoration:BoxDecoration(color:const Color(0xFF191F28),borderRadius:BorderRadius.circular(14)),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Text(label,style:const TextStyle(color:Colors.white54,fontSize:10)),const SizedBox(height:8),Text('${(value*100).toStringAsFixed(1)}%',style:TextStyle(color:color,fontSize:21,fontWeight:FontWeight.w800)),const SizedBox(height:5),Container(height:3,width:(82.0*value.clamp(0.0,1.0)).toDouble(),decoration:BoxDecoration(color:color,borderRadius:BorderRadius.circular(8)))]));
}

class _Panel extends StatelessWidget {
  const _Panel({required this.title,this.subtitle,required this.child});final String title;final String? subtitle;final Widget child;
  @override
  Widget build(BuildContext context)=>Container(padding:const EdgeInsets.all(16),decoration:BoxDecoration(color:const Color(0xFF191F28),borderRadius:BorderRadius.circular(18),border:Border.all(color:Colors.white.withValues(alpha:.035))),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Text(title,style:const TextStyle(fontWeight:FontWeight.w700,fontSize:13)),if(subtitle!=null)Padding(padding:const EdgeInsets.only(top:3),child:Text(subtitle!,style:const TextStyle(color:Colors.white38,fontSize:10))),const SizedBox(height:13),child]));
}

class _WarningBox extends StatelessWidget {
  const _WarningBox({required this.text});final String text;
  @override
  Widget build(BuildContext context)=>Container(padding:const EdgeInsets.all(12),decoration:BoxDecoration(color:amber.withValues(alpha:.08),borderRadius:BorderRadius.circular(13),border:Border.all(color:amber.withValues(alpha:.18))),child:Row(crossAxisAlignment:CrossAxisAlignment.start,children:[const Icon(Icons.science_outlined,color:amber,size:17),const SizedBox(width:9),Expanded(child:Text(text,style:const TextStyle(color:Colors.white70,fontSize:11,height:1.5)))]));
}

class _ConfusionMatrix extends StatelessWidget {
  const _ConfusionMatrix({required this.matrix});final List matrix;
  @override
  Widget build(BuildContext context){
    final names=(matrix.length==3)?['Good','Moderate','Poor']:['—','—','—'];
    final maxValue=matrix.expand((e)=>(e as List).map((v)=>_number(v))).fold<double>(0,(a,b)=>a>b?a:b);
    return Column(children:[
      const Text('Predicted →',style:TextStyle(color:Colors.white54,fontSize:10)),
      const SizedBox(height:7),
      Row(children:[const SizedBox(width:74),for(final name in names)Expanded(child:Center(child:Text(name,style:const TextStyle(fontSize:9,color:Colors.white54))))]),
      for(var i=0;i<3;i++)Row(children:[SizedBox(width:74,child:Text(names[i],style:const TextStyle(fontSize:9,color:Colors.white54))),for(var j=0;j<3;j++)Expanded(child:Container(margin:const EdgeInsets.all(3),height:49,decoration:BoxDecoration(color:_heat(_number((matrix.length>i?(matrix[i] as List)[j]:0)),maxValue),borderRadius:BorderRadius.circular(9)),child:Center(child:Text(matrix.length>i?'${(matrix[i] as List)[j]}':'—',style:const TextStyle(fontSize:12,fontWeight:FontWeight.w700)))))]),
      const SizedBox(height:5),const Text('Actual ↓',style:TextStyle(color:Colors.white38,fontSize:9)),
    ]);
  }
  Color _heat(double n,double max)=>Color.lerp(const Color(0xFF242B35),coral,max<=0?0.0:(n/max).clamp(0.0,1.0).toDouble())!;
}

class _EquationRow extends StatelessWidget {
  const _EquationRow({required this.name,required this.formula});final String name,formula;
  @override
  Widget build(BuildContext context)=>Padding(padding:const EdgeInsets.symmetric(vertical:7),child:Row(crossAxisAlignment:CrossAxisAlignment.start,children:[SizedBox(width:190,child:Text(name,style:const TextStyle(color:Colors.white70,fontSize:10,fontWeight:FontWeight.w700))),Expanded(child:Text(formula,style:const TextStyle(color:Colors.white54,fontSize:10)))]));
}

class _Legend extends StatelessWidget {const _Legend({required this.color,required this.label});final Color color;final String label;@override Widget build(BuildContext context)=>Row(mainAxisSize:MainAxisSize.min,children:[Container(width:7,height:7,decoration:BoxDecoration(color:color,shape:BoxShape.circle)),const SizedBox(width:5),Text(label,style:const TextStyle(fontSize:9,color:Colors.white54))]);}
class _RocLegend extends StatelessWidget {const _RocLegend({required this.label,required this.color,required this.auc});final String label;final Color color;final double auc;@override Widget build(BuildContext context)=>Row(mainAxisSize:MainAxisSize.min,children:[Container(width:7,height:7,decoration:BoxDecoration(color:color,shape:BoxShape.circle)),const SizedBox(width:5),Text('$label AUC ${auc.toStringAsFixed(2)}',style:const TextStyle(fontSize:9,color:Colors.white54))]);}

Widget _maybeExpand(bool expanded,Widget child)=>expanded?Expanded(child:child):child;
List<double> _numbers(dynamic value)=>value is List?value.map(_number).toList():[];
double _number(dynamic value)=>value is num?value.toDouble():0.0;
double _max(List<double> values)=>values.isEmpty?1:values.reduce((a,b)=>a>b?a:b);
Color _classColor(String label)=>label=='Good'?mint:label=='Moderate'?amber:coral;
String _featureLabel(String value)=>value.replaceAll('_',' ').replaceAll('mq135 adc raw','MQ-135 ADC raw').replaceAll('temperature c','temperature °C').replaceAll('humidity pct','humidity %').replaceAll('illuminance lux','light lux').replaceAll('noise dba','noise dBA');

