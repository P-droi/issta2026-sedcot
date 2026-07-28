#include <string.h>
#include <stdio.h>
#include <stdlib.h>
//smart phone coding ><
int main(void){
	int n;
	scanf("%d",&n);
	char str[n][11];
	for(int i = 0;i < n;i++)scanf("%s",str[i]);
	qsort(str,n,11,strcmp);
	unsigned count_array[200000] = {};
	for(int i = 0; i < n - 1;i++)
	    if(!strcmp(str[i],str[i + 1])){
	    	count_array[i]++;
	    	count_array[i + 1] += count_array[i];
	    	count_array[i + 1]++;
	    	}
	 unsigned max = 0;
	 for(int i = 0;i < n;i++)if(count_array[i] > max)
	    	max = count_array[i];
	    	
	 for(int i = 0;i < n;i++)if(count_array[i] == max)
	    	puts(str[i]);
	    	
	  return 0;
}